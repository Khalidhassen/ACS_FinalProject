#include "concurrent_table.hpp"
#include <array>
#include <charconv>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <numeric>
#include "runtime.hpp"

struct Op {std::uint64_t key,value;std::uint32_t ordinal;unsigned char kind;}; // 0=find, 1=insert, 2=erase
struct alignas(64) Worker {
    std::vector<Op> trace;std::vector<unsigned char> answers;
    std::vector<std::uint64_t> latency,baseline;
    std::array<std::uint64_t,3> attempts{},success{};
    std::uint64_t checksum=0;
};
static std::uint64_t integer(const char* text,std::uint64_t lo,std::uint64_t hi){
    std::string s(text);std::uint64_t v=0;auto r=std::from_chars(s.data(),s.data()+s.size(),v);
    if(r.ec!=std::errc()||r.ptr!=s.data()+s.size()||v<lo||v>hi)throw std::invalid_argument("Invalid integer: "+s);
    return v;
}
static std::vector<int> cpu_list(const char* text,std::size_t threads){
    std::stringstream in(text);std::string token;std::vector<int> cpus;
    while(std::getline(in,token,','))cpus.push_back(int(integer(token.c_str(),0,CPU_SETSIZE-1)));
    a4::require(cpus.size()==threads,"CPU list size != workers");
    auto sorted=cpus;std::sort(sorted.begin(),sorted.end());a4::require(std::adjacent_find(sorted.begin(),sorted.end())==sorted.end(),"Duplicate worker CPUs");
    const auto allowed=a4::allowed_cpus();for(int c:cpus)a4::require(std::find(allowed.begin(),allowed.end(),c)!=allowed.end(),"Disallowed CPU");return cpus;
}
__attribute__((noinline,noipa))static bool execute(a4::Table& table,const Op& op){
    if(op.kind==1)return table.insert(op.key,op.value);
    if(op.kind==2)return table.erase(op.key);
    std::uint64_t v=0;const bool found=table.find(op.key,v);
    if(found&&v!=op.value)throw std::runtime_error("Wrong value from concurrent find");
    return found;
}
__attribute__((noinline,noipa))static bool baseline(std::uint64_t x){return (x&1)!=0;}
static std::vector<Worker> traces(std::size_t n,std::size_t threads,const std::string& workload,const std::string& distribution,std::uint64_t seed){
    std::vector<Op> operations;operations.reserve(n);auto rng=seed;
    for(std::size_t i=0;i<n;++i){
        unsigned char kind=0;std::size_t id=0;
        if(workload=="insert"){kind=1;id=i;}
        else{
            id=(distribution=="hot"&&a4::random_next(rng)%10<9)?(a4::random_next(rng)%std::min<std::size_t>(64,n))*n/std::min<std::size_t>(64,n):a4::random_next(rng)%n;
            if(workload=="lookup"){if(a4::random_next(rng)&1)id+=n;}
            else if(workload=="mixed")kind=i%20<14?0:i%20<17?1:2;
            else kind=i%10<2?0:i%10<6?1:2; // 20% reads / 40% insert / 40% erase
        }
        const auto k=a4::key(id,seed);operations.push_back({k,a4::value(k),std::uint32_t(id),kind});
    }
    for(std::size_t i=n;i>1;--i)std::swap(operations[i-1],operations[a4::random_next(rng)%i]);
    std::vector<Worker> workers(threads);
    for(std::size_t i=0;i<n;++i)workers[i%threads].trace.push_back(operations[i]);
    for(auto& w:workers){w.answers.resize(w.trace.size());w.latency.reserve(257);w.baseline.reserve(257);}
    return workers;
}
static void prefill(a4::Table& table,std::size_t n,const std::string& workload,std::uint64_t seed){
    const auto initial=workload=="lookup"?n:workload=="insert"?0:n/2;
    for(std::size_t i=0;i<initial;++i){const auto k=a4::key(i,seed);a4::require(table.insert(k,a4::value(k)),"Prefill duplicate");}
}
static void verify(a4::Table& table,const std::vector<Worker>& workers,std::size_t n,const std::string& workload,std::uint64_t seed){
    std::vector<int> live(n,0);const auto initial=workload=="lookup"?n:workload=="insert"?0:n/2;
    std::fill(live.begin(),live.begin()+initial,1);
    for(const auto& w:workers)for(std::size_t i=0;i<w.trace.size();++i){
        const auto& op=w.trace[i];const auto ok=w.answers[i];a4::require(ok<=1,"Invalid answer");
        if(op.kind==1)live[op.ordinal]+=ok;
        else if(op.kind==2)live[op.ordinal]-=ok;
        else if(workload=="lookup")a4::require(bool(ok)==(op.ordinal<n),"Wrong immutable lookup result");
        if(workload=="insert")a4::require(ok,"Fresh unique insertion was rejected");
    }
    std::vector<a4::Entry> expected;
    for(std::size_t i=0;i<n;++i){a4::require(live[i]==0||live[i]==1,"Per-key successful update balance invalid");if(live[i]){const auto k=a4::key(i,seed);expected.push_back({k,a4::value(k)});}}
    std::sort(expected.begin(),expected.end(),[](const a4::Entry&a,const a4::Entry&b){return a.key<b.key;});
    const auto actual=table.snapshot_quiescent();a4::require(actual.size()==expected.size(),"Wrong final size");
    for(std::size_t i=0;i<actual.size();++i)a4::require(actual[i].key==expected[i].key&&actual[i].value==expected[i].value,"Wrong per-key final state");
}
static int table_bench(int argc,char**argv){
    if(argc!=10&&argc!=11)throw std::invalid_argument("table coarse|striped lookup|insert|update|mixed n threads rounds seed uniform|hot cpus [--dump]");
    const std::string strategy=argv[2],workload=argv[3],distribution=argv[8];
    a4::require(strategy=="coarse"||strategy=="striped","Unknown strategy");
    a4::require(workload=="lookup"||workload=="insert"||workload=="update"||workload=="mixed","Unknown workload");
    a4::require(distribution=="uniform"||distribution=="hot","Unknown distribution");
    a4::require(!(workload=="insert"&&distribution=="hot"),"Fresh insertion workload uses uniform unique keys");
    const auto n=std::size_t(integer(argv[4],20,1000000)),threads=std::size_t(integer(argv[5],1,32)),rounds=std::size_t(integer(argv[6],1,256));
    a4::require(n%20==0,"n must be divisible by 20 for exact workload fractions");
    const auto seed=integer(argv[7],0,UINT64_MAX);const auto cpus=cpu_list(argv[9],threads);
    const bool dump=argc==11;if(dump)a4::require(std::string(argv[10])=="--dump"&&n<=2000&&rounds==1,"Dump is only for a small one-round check");
    auto workers=traces(n,threads,workload,distribution,seed);
    std::uint64_t trace_checksum=0;std::size_t trace_bytes=0;
    for(const auto& w:workers){trace_bytes+=w.trace.capacity()*sizeof(Op);for(const auto& op:w.trace)trace_checksum=a4::mix(trace_checksum^op.key^op.value^(std::uint64_t(op.kind)<<62));}
    const auto buckets=a4::buckets_for(n),locks=strategy=="coarse"?1:std::min<std::size_t>(64,buckets);
    double elapsed=0,cpu=0;long voluntary=0,involuntary=0,faults=0;
    std::array<std::uint64_t,3> attempts{},success{};std::uint64_t checksum=0;
    std::vector<double> round_times;std::vector<int> actual_cpus;std::size_t final_size=0;
    auto phase=[&](bool instrument){
        a4::Table table(buckets,locks);prefill(table,n,workload,seed);
        for(auto& w:workers){w.attempts.fill(0);w.success.fill(0);w.checksum=0;w.latency.clear();w.baseline.clear();}
        const auto run=a4::parallel(cpus,[&](std::size_t id){
            auto& w=workers[id];const auto stride=std::max<std::size_t>(1,(w.trace.size()+255)/256);
            for(std::size_t i=0;i<w.trace.size();++i){
                const auto& op=w.trace[i];bool answer;
                if(instrument&&i%stride==0){
                    const auto a=a4::Clock::now();answer=execute(table,op);const auto b=a4::Clock::now();
                    w.latency.push_back(std::uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count()));
                    const auto c=a4::Clock::now();const auto v=baseline(op.key);const auto d=a4::Clock::now();
                    w.checksum+=v;w.baseline.push_back(std::uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(d-c).count()));
                }else answer=execute(table,op);
                w.answers[i]=answer;++w.attempts[op.kind];w.success[op.kind]+=answer;
                if(op.kind==0&&answer)w.checksum+=op.value;
            }
        });
        verify(table,workers,n,workload,seed);final_size=table.snapshot_quiescent().size();actual_cpus=run.actual_cpus;
        return run;
    };
    // One excluded warmup round, with the same reset/verification rules.
    phase(false);
    const auto empty_gate=a4::parallel(cpus,[](std::size_t){});
    const auto bulk_driver_start=a4::Clock::now();
    for(std::size_t r=0;r<rounds;++r){
        const auto run=phase(false);elapsed+=run.wall;cpu+=run.cpu;voluntary+=run.voluntary;involuntary+=run.involuntary;faults+=run.minor_faults;round_times.push_back(run.wall);
        for(const auto& w:workers){for(unsigned k=0;k<3;++k){attempts[k]+=w.attempts[k];success[k]+=w.success[k];}checksum+=w.checksum;}
    }
    const double bulk_driver_wall=std::chrono::duration<double>(a4::Clock::now()-bulk_driver_start).count();
    const auto bulk_final_size=final_size;
    const auto latency_run=phase(true);std::vector<std::uint64_t> latency,base;
    for(const auto& w:workers){latency.insert(latency.end(),w.latency.begin(),w.latency.end());base.insert(base.end(),w.baseline.begin(),w.baseline.end());}
    a4::require(!latency.empty()&&latency.size()==base.size(),"Missing latency samples");
    std::cout<<std::setprecision(17)<<"{\"kind\":\"table\",\"strategy\":\""<<strategy<<"\",\"workload\":\""<<workload<<"\",\"distribution\":\""<<distribution
        <<"\",\"n\":"<<n<<",\"threads\":"<<threads<<",\"rounds\":"<<rounds<<",\"seed\":"<<seed<<",\"bucket_count\":"<<buckets<<",\"lock_count\":"<<locks<<",\"lock_bytes\":"<<locks*sizeof(a4::Lock)
        <<",\"trace_checksum\":"<<trace_checksum<<",\"trace_allocated_bytes\":"<<trace_bytes<<",\"bulk_driver_wall_seconds\":"<<bulk_driver_wall
        <<",\"total_operations\":"<<n*rounds<<",\"total_seconds\":"<<elapsed<<",\"process_cpu_seconds\":"<<cpu<<",\"mops_s\":"<<double(n*rounds)/elapsed/1e6
        <<",\"ns_per_operation\":"<<elapsed*1e9/double(n*rounds)<<",\"voluntary_context_switches\":"<<voluntary<<",\"involuntary_context_switches\":"<<involuntary<<",\"minor_faults\":"<<faults
        <<",\"gate_only_seconds\":"<<empty_gate.wall<<",\"bulk_final_size\":"<<bulk_final_size<<",\"latency_final_size\":"<<final_size<<",\"latency_phase_seconds\":"<<latency_run.wall
        <<",\"latency_samples_count\":"<<latency.size()<<",\"latency_p50_ns\":"<<a4::quantile(latency,.5)<<",\"latency_p95_ns\":"<<a4::quantile(latency,.95)<<",\"latency_p99_ns\":"<<a4::quantile(latency,.99)
        <<",\"baseline_p95_ns\":"<<a4::quantile(base,.95)<<",\"baseline_p99_ns\":"<<a4::quantile(base,.99)<<",\"checksum\":"<<checksum
        <<",\"attempts_find_insert_erase\":";a4::json_array(attempts);std::cout<<",\"success_find_insert_erase\":";a4::json_array(success);
    std::cout<<",\"round_seconds\":";a4::json_array(round_times);std::cout<<",\"requested_cpus\":";a4::json_array(cpus);std::cout<<",\"actual_cpus\":";a4::json_array(actual_cpus);
    std::cout<<",\"latency_samples_ns\":";a4::json_array(latency);std::cout<<",\"baseline_samples_ns\":";a4::json_array(base);
    if(dump){std::cout<<",\"traces\":[";bool first=true;for(const auto& w:workers)for(std::size_t i=0;i<w.trace.size();++i){if(!first)std::cout<<',';first=false;const auto& o=w.trace[i];std::cout<<'['<<unsigned(o.kind)<<','<<o.key<<','<<o.value<<','<<unsigned(w.answers[i])<<']';}std::cout<<']';}
    std::cout<<",\"correctness\":\"PASS\"}\n";return 0;
}
struct AtomicCounter{std::atomic<std::uint64_t> value{0};};
struct alignas(64) PaddedCounter{std::atomic<std::uint64_t> value{0};};
static_assert(sizeof(PaddedCounter)==64&&sizeof(AtomicCounter)==8,"Unexpected atomic counter layout");
static int counter_bench(int argc,char**argv){
    if(argc!=6)throw std::invalid_argument("counter packed|padded|shared threads iterations cpus");
    const std::string layout=argv[2];a4::require(layout=="packed"||layout=="padded"||layout=="shared","Unknown counter layout");
    const auto threads=std::size_t(integer(argv[3],1,32)),iterations=std::size_t(integer(argv[4],1,50000000));const auto cpus=cpu_list(argv[5],threads);
    alignas(64) std::array<AtomicCounter,32> packed{};std::array<PaddedCounter,32> padded{};
    a4::require(packed[0].value.is_lock_free(),"Atomic counter is not lock-free on this platform");
    std::vector<std::atomic<std::uint64_t>*> targets;std::vector<std::uint64_t> offsets;
    const auto first=reinterpret_cast<std::uintptr_t>(layout=="padded"?&padded[0].value:&packed[0].value);
    a4::require(first%64==0,"Counter base not 64-byte aligned");
    for(std::size_t i=0;i<threads;++i){auto* p=layout=="padded"?&padded[i].value:layout=="shared"?&packed[0].value:&packed[i].value;targets.push_back(p);offsets.push_back(reinterpret_cast<std::uintptr_t>(p)-first);}
    // Relaxed atomics retain real RMWs. Distinct counters are logically independent.
    const auto run=a4::parallel(cpus,[&](std::size_t id){for(std::size_t i=0;i<iterations;++i)targets[id]->fetch_add(1,std::memory_order_relaxed);});
    std::vector<std::uint64_t> counts;std::uint64_t sum=0;
    for(std::size_t i=0;i<(layout=="shared"?1:threads);++i){const auto v=targets[i]->load(std::memory_order_relaxed);counts.push_back(v);sum+=v;a4::require(v==iterations*(layout=="shared"?threads:1),"Counter total mismatch");}
    std::cout<<std::setprecision(17)<<"{\"kind\":\"counter\",\"layout\":\""<<layout<<"\",\"threads\":"<<threads<<",\"iterations_per_thread\":"<<iterations<<",\"total_operations\":"<<threads*iterations
        <<",\"total_seconds\":"<<run.wall<<",\"process_cpu_seconds\":"<<run.cpu<<",\"mops_s\":"<<double(sum)/run.wall/1e6<<",\"ns_per_operation\":"<<run.wall*1e9/sum
        <<",\"counter_base_mod64\":"<<first%64<<",\"counter_stride_bytes\":"<<(layout=="padded"?64:layout=="packed"?8:0)<<",\"checksum\":"<<sum
        <<",\"voluntary_context_switches\":"<<run.voluntary<<",\"involuntary_context_switches\":"<<run.involuntary<<",\"minor_faults\":"<<run.minor_faults<<",\"requested_cpus\":";a4::json_array(cpus);
    std::cout<<",\"actual_cpus\":";a4::json_array(run.actual_cpus);std::cout<<",\"counter_offsets_bytes\":";a4::json_array(offsets);std::cout<<",\"counter_values\":";a4::json_array(counts);std::cout<<",\"correctness\":\"PASS\"}\n";return 0;
}
int main(int argc,char**argv){try{if(argc<2)throw std::invalid_argument("Expected table or counter");const std::string kind=argv[1];if(kind=="table")return table_bench(argc,argv);if(kind=="counter")return counter_bench(argc,argv);throw std::invalid_argument("Unknown benchmark kind");}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
