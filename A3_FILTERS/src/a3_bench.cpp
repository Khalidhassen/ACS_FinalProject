#include "filters.hpp"
#include <charconv>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <memory>
#include <numeric>
#include <sched.h>
#include <string>
#include <type_traits>

using Clock=std::chrono::steady_clock;
using a3::key;
struct Query {std::uint64_t key;bool negative;};
struct Options {
    std::string filter,mode;
    std::size_t n,queries,repetitions,accuracy,samples;
    unsigned bits,negative_percent;
    double target,load;
    std::uint64_t seed;
    bool dump=false;
};
static double seconds(Clock::time_point begin){return std::chrono::duration<double>(Clock::now()-begin).count();}
static std::uint64_t integer(const char* s,std::uint64_t low,std::uint64_t high) {
    const std::string text(s);std::uint64_t v=0;auto r=std::from_chars(text.data(),text.data()+text.size(),v);
    if(r.ec!=std::errc()||r.ptr!=text.data()+text.size()||v<low||v>high)throw std::invalid_argument("Invalid integer: "+text);
    return v;
}
static double real(const char* s,double low,double high) {
    std::size_t used=0;const std::string text(s);const double v=std::stod(text,&used);
    if(used!=text.size()||!std::isfinite(v)||v<low||v>high)throw std::invalid_argument("Invalid real argument: "+text);
    return v;
}
template<class T>static void array_json(const T& values) {
    std::cout<<'[';bool first=true;for(auto v:values){if(!first)std::cout<<',';first=false;std::cout<<v;}std::cout<<']';
}
static std::vector<int> affinity() {
    cpu_set_t mask;CPU_ZERO(&mask);if(sched_getaffinity(0,sizeof(mask),&mask))throw std::runtime_error("Affinity query failed");
    std::vector<int> result;for(int i=0;i<CPU_SETSIZE;++i)if(CPU_ISSET(i,&mask))result.push_back(i);return result;
}
template<class F>__attribute__((noinline,noipa))static std::uint64_t lookup_batch(const F& filter,const std::vector<Query>& queries,std::size_t repetitions) {
    std::uint64_t found=0;
    for(std::size_t r=0;r<repetitions;++r){
        asm volatile("" ::: "memory"); // do not hoist an unchanged table across passes
        for(const auto& q:queries)found+=filter.contains(q.key);
    }
    return found;
}
template<class F>__attribute__((noinline,noipa))static bool lookup_one(const F& filter,std::uint64_t k){return filter.contains(k);}
__attribute__((noinline,noipa))static bool timer_baseline(std::uint64_t k){return (k&1)!=0;}
static std::uint64_t percentile(std::vector<std::uint64_t> values,double p) {
    std::sort(values.begin(),values.end());return values[std::size_t(std::ceil(p*values.size()))-1];
}
template<class F>static void dump_filter(const F& f) {
    std::cout<<",\"filter_seed\":"<<f.seed;
    if constexpr(std::is_same_v<F,a3::BlockedBloom>) {
        std::vector<std::uint64_t> words;for(const auto& b:f.blocks)for(auto w:b.word)words.push_back(w);
        std::cout<<",\"bloom_blocks\":"<<f.blocks.size()<<",\"bloom_hashes\":"<<f.hashes<<",\"words\":";array_json(words);
    } else {
        std::cout<<",\"slots\":"<<f.data.count<<",\"words\":";array_json(f.data.words);
        if constexpr(std::is_same_v<F,a3::XorFilter>)std::cout<<",\"segment\":"<<f.segment;
        else std::cout<<",\"buckets\":"<<f.buckets;
    }
}

template<class F,class Factory>static int benchmark(const Options& o,Factory create) {
    const auto expected=o.mode=="dynamic"?std::max<std::size_t>(1,std::size_t(o.n*o.load)):o.n;
    std::vector<std::uint64_t> inputs;inputs.reserve(expected);
    for(std::size_t i=0;i<expected;++i)inputs.push_back(key(i,false,o.seed));
    std::vector<std::size_t> rejected;
    std::vector<std::uint64_t> accepted;accepted.reserve(expected);
    const auto build_start=Clock::now();F filter=create();
    if constexpr(std::is_same_v<F,a3::XorFilter>) {
        if(!filter.build(inputs,o.seed^0xd1310ba698dfb5acULL))throw std::runtime_error("XOR construction failed after bounded retries; preserve failed session");
    }else {
        for(std::size_t i=0;i<inputs.size();++i)if(!filter.insert(inputs[i]))rejected.push_back(i);
    }
    const double build_seconds=seconds(build_start);
    std::size_t ri=0;
    for(std::size_t i=0;i<inputs.size();++i){if(ri<rejected.size()&&rejected[ri]==i){++ri;continue;}accepted.push_back(inputs[i]);}
    if(accepted.empty())throw std::runtime_error("No accepted keys available for lookup study");
    const std::size_t initial_inserted=accepted.size();
    std::size_t initial_false_negatives=0;
    for(auto k:accepted)initial_false_negatives+=!filter.contains(k);
    if(initial_false_negatives)throw std::runtime_error("False negatives among accepted keys");
    std::uint64_t false_positives=0;
    for(std::size_t i=0;i<o.accuracy;++i)false_positives+=filter.contains(key(1000000000ULL+i,true,o.seed));
    std::vector<Query> queries;queries.reserve(o.queries);
    const auto negative_count=o.queries*o.negative_percent/100;
    std::uint64_t rng=o.seed^0x2ffd72dbd01adfb7ULL;
    for(std::size_t i=0;i<o.queries;++i)queries.push_back({i<negative_count?key(2000000000ULL+i,true,o.seed):accepted[a3::random_next(rng)%accepted.size()],i<negative_count});
    for(std::size_t i=queries.size();i>1;--i)std::swap(queries[i-1],queries[a3::random_next(rng)%i]);
    const auto warm_hits=lookup_batch(filter,queries,1);
    if(warm_hits<queries.size()-negative_count)throw std::runtime_error("Missing positive queries");
    const auto lookup_start=Clock::now();const auto hits=lookup_batch(filter,queries,o.repetitions);const double lookup_seconds=seconds(lookup_start);
    if(hits!=warm_hits*o.repetitions)throw std::runtime_error("Lookup checksum changed across passes");
    std::vector<std::uint64_t> latency,baseline;latency.reserve(o.samples);baseline.reserve(o.samples);
    std::uint64_t sample_hits=0,baseline_hits=0;
    for(std::size_t i=0;i<o.samples;++i) {
        const auto k=queries[a3::random_next(rng)%queries.size()].key;
        const auto t0=Clock::now();const bool hit=lookup_one(filter,k);const auto t1=Clock::now();
        sample_hits+=hit;latency.push_back(std::uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(t1-t0).count()));
        const auto b0=Clock::now();const bool empty=timer_baseline(k);const auto b1=Clock::now();
        baseline_hits+=empty;baseline.push_back(std::uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(b1-b0).count()));
    }
    const auto cpu_mask=affinity();const int cpu_after_lookup=sched_getcpu();
    std::uint64_t initial_relocations=0,initial_failures=0;unsigned initial_max_kicks=0,attempts=1,hash_count=0;
    std::array<std::uint64_t,6> initial_hist{},pressure_hist{};
    double initial_load=0,insert_start_load=0,insert_end_load=0,delete_end_load=0,insert_seconds=0,delete_seconds=0;
    std::size_t inserted_batch=0,insert_successes=0,delete_count=0,deleted_positive=0,remaining_fn=0;
    std::uint64_t pressure_relocations=0,pressure_failures=0;unsigned pressure_max=0;
    std::size_t build_aux_bytes=0,capacity=0;
    if constexpr(std::is_same_v<F,a3::CuckooFilter>) {
        initial_load=filter.load();capacity=filter.data.count;initial_relocations=filter.relocations;initial_failures=filter.failures;initial_max_kicks=filter.max_relocations;initial_hist=filter.relocation_hist;
        if(o.mode=="dynamic") {
            insert_start_load=filter.load();inserted_batch=std::max<std::size_t>(1,std::min<std::size_t>(20000,capacity/100));
            std::vector<std::uint64_t> new_keys(inserted_batch);std::vector<unsigned char> ok(inserted_batch);
            for(std::size_t i=0;i<inserted_batch;++i)new_keys[i]=key(expected+i,false,o.seed);
            filter.reset_statistics();const auto start=Clock::now();
            for(std::size_t i=0;i<inserted_batch;++i)ok[i]=filter.insert(new_keys[i]);
            insert_seconds=seconds(start);insert_end_load=filter.load();
            pressure_relocations=filter.relocations;pressure_failures=filter.failures;pressure_max=filter.max_relocations;pressure_hist=filter.relocation_hist;
            for(std::size_t i=0;i<inserted_batch;++i)if(ok[i]){accepted.push_back(new_keys[i]);++insert_successes;}
            for(auto k:accepted)if(!filter.contains(k))throw std::runtime_error("Insertion failure/rollback corrupted an accepted key");
            delete_count=std::min(inserted_batch,accepted.size());
            std::size_t delete_failed=0;const auto deletion_start=Clock::now();
            for(std::size_t i=0;i<delete_count;++i)delete_failed+=!filter.erase_known_present(accepted[i]);
            delete_seconds=seconds(deletion_start);delete_end_load=filter.load();
            if(delete_failed)throw std::runtime_error("Known-present deletion failed");
            for(std::size_t i=delete_count;i<accepted.size();++i)remaining_fn+=!filter.contains(accepted[i]);
            for(std::size_t i=0;i<delete_count;++i)deleted_positive+=filter.contains(accepted[i]);
            if(remaining_fn)throw std::runtime_error("Deletion corrupted remaining members");
            if(filter.inserted!=accepted.size()-delete_count)throw std::runtime_error("Cuckoo occupancy mismatch");
        }
    }else if constexpr(std::is_same_v<F,a3::XorFilter>) {attempts=filter.build_attempts;build_aux_bytes=filter.build_aux_bytes;capacity=filter.data.count;}
    else {hash_count=filter.hashes;capacity=filter.blocks.size()*512;}
    const auto allocated=filter.owned_bytes();
    std::cout<<std::setprecision(17)<<"{\"filter\":\""<<o.filter<<"\",\"mode\":\""<<o.mode<<"\",\"n_spec\":"<<o.n
        <<",\"requested_insertions\":"<<expected<<",\"initial_inserted\":"<<initial_inserted<<",\"fingerprint_bits\":"<<o.bits<<",\"target_fpr\":"<<o.target
        <<",\"requested_load\":"<<o.load<<",\"initial_load\":"<<initial_load<<",\"capacity_slots_or_bloom_bits\":"<<capacity
        <<",\"seed\":"<<o.seed<<",\"bloom_hashes\":"<<hash_count<<",\"filter_owned_bytes\":"<<allocated<<",\"payload_allocated_bytes\":"<<filter.payload_bytes()
        <<",\"allocated_bits_per_initial_key\":"<<8.0*allocated/initial_inserted<<",\"payload_bits_per_initial_key\":"<<8.0*filter.payload_bytes()/initial_inserted
        <<",\"xor_construction_auxiliary_bytes\":"<<build_aux_bytes<<",\"build_attempts\":"<<attempts<<",\"build_seconds\":"<<build_seconds
        <<",\"initial_insert_failures\":"<<initial_failures<<",\"initial_relocations\":"<<initial_relocations<<",\"initial_max_relocations\":"<<initial_max_kicks
        <<",\"initial_relocation_hist\":";array_json(initial_hist);
    std::cout<<",\"accuracy_negative_queries\":"<<o.accuracy<<",\"false_positives\":"<<false_positives<<",\"measured_fpr\":"<<double(false_positives)/o.accuracy
        <<",\"negative_percent\":"<<o.negative_percent<<",\"query_pool_size\":"<<o.queries<<",\"query_pool_negatives\":"<<negative_count<<",\"query_repetitions\":"<<o.repetitions
        <<",\"lookup_operations\":"<<o.queries*o.repetitions<<",\"lookup_seconds\":"<<lookup_seconds<<",\"lookup_mops_s\":"<<double(o.queries*o.repetitions)/lookup_seconds/1e6
        <<",\"lookup_ns_per_query\":"<<lookup_seconds*1e9/(o.queries*o.repetitions)<<",\"warm_hits\":"<<warm_hits<<",\"lookup_hits\":"<<hits
        <<",\"latency_samples_count\":"<<o.samples<<",\"latency_p50_ns\":"<<percentile(latency,.5)<<",\"latency_p95_ns\":"<<percentile(latency,.95)<<",\"latency_p99_ns\":"<<percentile(latency,.99)
        <<",\"timer_baseline_p50_ns\":"<<percentile(baseline,.5)<<",\"timer_baseline_p95_ns\":"<<percentile(baseline,.95)<<",\"timer_baseline_p99_ns\":"<<percentile(baseline,.99)
        <<",\"latency_sample_hits\":"<<sample_hits<<",\"timer_baseline_hits\":"<<baseline_hits<<",\"latency_samples_ns\":";array_json(latency);
    std::cout<<",\"timer_baseline_samples_ns\":";array_json(baseline);
    std::cout<<",\"dynamic_insert_start_load\":"<<insert_start_load<<",\"dynamic_insert_end_load\":"<<insert_end_load<<",\"dynamic_delete_end_load\":"<<delete_end_load
        <<",\"dynamic_insert_attempts\":"<<inserted_batch<<",\"dynamic_insert_successes\":"<<insert_successes<<",\"dynamic_insert_failures\":"<<pressure_failures
        <<",\"dynamic_insert_seconds\":"<<insert_seconds<<",\"dynamic_insert_relocations\":"<<pressure_relocations<<",\"dynamic_insert_max_relocations\":"<<pressure_max
        <<",\"dynamic_insert_relocation_hist\":";array_json(pressure_hist);
    std::cout<<",\"dynamic_deletions\":"<<delete_count<<",\"dynamic_delete_seconds\":"<<delete_seconds<<",\"deleted_keys_still_positive\":"<<deleted_positive
        <<",\"post_update_false_negatives\":"<<remaining_fn<<",\"initial_false_negatives\":"<<initial_false_negatives<<",\"actual_cpu\":"<<cpu_after_lookup<<",\"actual_affinity\":";array_json(cpu_mask);
    std::cout<<",\"correctness\":\"PASS\"";
    if(o.dump) {
        std::vector<std::uint64_t> neg,member_answers,negative_answers;
        for(auto k:accepted)member_answers.push_back(filter.contains(k));
        for(std::size_t i=0;i<o.accuracy;++i){auto k=key(1000000000ULL+i,true,o.seed);neg.push_back(k);negative_answers.push_back(filter.contains(k));}
        std::cout<<",\"accepted_keys\":";array_json(accepted);std::cout<<",\"negative_keys\":";array_json(neg);
        std::cout<<",\"member_answers\":";array_json(member_answers);std::cout<<",\"negative_answers\":";array_json(negative_answers);dump_filter(filter);
    }
    std::cout<<"}\n";return 0;
}

static int run(int argc,char**argv) {
    if(argc!=13&&argc!=14)throw std::invalid_argument("Usage: a3_bench bloom|xor|cuckoo lookup|dynamic n_or_capacity bits target_fpr load negative_percent queries repetitions seed accuracy_queries latency_samples [--dump]");
    Options o;o.filter=argv[1];o.mode=argv[2];
    if((o.filter!="bloom"&&o.filter!="xor"&&o.filter!="cuckoo")||(o.mode!="lookup"&&o.mode!="dynamic"))throw std::invalid_argument("Unknown filter or study mode");
    if(o.mode=="dynamic"&&o.filter!="cuckoo")throw std::invalid_argument("Only Cuckoo supports the dynamic study");
    o.n=integer(argv[3],1,10000000);o.bits=unsigned(integer(argv[4],o.filter=="bloom"?0:1,16));
    if(o.filter=="bloom"&&o.bits!=0)throw std::invalid_argument("Bloom uses bits=0; its size comes from target_fpr");
    o.target=real(argv[5],.000001,.2);o.load=real(argv[6],.05,.99);o.negative_percent=unsigned(integer(argv[7],0,100));
    o.queries=integer(argv[8],1,5000000);o.repetitions=integer(argv[9],1,10000);o.seed=integer(argv[10],0,UINT64_MAX);
    o.accuracy=integer(argv[11],1,5000000);o.samples=integer(argv[12],1,100000);
    o.dump=argc==14;
    if(o.dump&&(std::string(argv[13])!="--dump"||o.n>2000||o.accuracy>2000||o.mode=="dynamic"))throw std::invalid_argument("--dump is for small lookup correctness cases only");
    if(o.queries*o.repetitions>2000000000ULL)throw std::invalid_argument("Too many lookup operations");
    if(o.mode=="dynamic"&&(o.n<4||(o.n&(o.n-1))))throw std::invalid_argument("Dynamic n is a power-of-two capacity >=4");
    if(o.filter=="bloom")return benchmark<a3::BlockedBloom>(o,[&](){return a3::BlockedBloom(o.n,o.target,o.seed^0xd1310ba698dfb5acULL);});
    if(o.filter=="xor")return benchmark<a3::XorFilter>(o,[&](){return a3::XorFilter(o.n,o.bits);});
    return benchmark<a3::CuckooFilter>(o,[&](){return a3::CuckooFilter(o.mode=="dynamic"?o.n:a3::CuckooFilter::capacity_for(o.n,o.load),o.bits,o.seed^0xd1310ba698dfb5acULL);});
}
int main(int argc,char**argv){try{return run(argc,argv);}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
