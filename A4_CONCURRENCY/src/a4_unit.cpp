#include "concurrent_table.hpp"
#include <array>
#include <atomic>
#include <iostream>
#include <unordered_map>
#include "runtime.hpp"

static std::vector<int> cpus(std::size_t n){auto c=a4::allowed_cpus();c.resize(std::min(c.size(),n));return c;}
static void equal(a4::Table& table,const std::unordered_map<std::uint64_t,std::uint64_t>& reference){
    const auto snapshot=table.snapshot_quiescent();a4::require(snapshot.size()==reference.size(),"Reference size mismatch");
    for(const auto& e:snapshot){const auto it=reference.find(e.key);a4::require(it!=reference.end()&&it->second==e.value,"Reference state mismatch");}
}
static void serial(std::size_t locks,std::uint64_t seed){
    a4::Table table(128,locks);std::unordered_map<std::uint64_t,std::uint64_t> ref;auto rng=seed;
    for(unsigned i=0;i<20000;++i){
        const auto key=a4::random_next(rng)%1024,val=a4::random_next(rng);const auto op=a4::random_next(rng)%3;
        if(op==0){const bool expected=ref.emplace(key,val).second;a4::require(table.insert(key,val)==expected,"Serial insert return mismatch");}
        else if(op==1){std::uint64_t actual=0;const auto it=ref.find(key);const auto found=table.find(key,actual);a4::require(found==(it!=ref.end()),"Serial find presence mismatch");if(found)a4::require(actual==it->second,"Serial find value mismatch");}
        else a4::require(table.erase(key)==bool(ref.erase(key)),"Serial erase return mismatch");
        if(i%997==0)equal(table,ref);
    }
    equal(table,ref);
    a4::Table collision(1,1);for(unsigned i=0;i<400;++i)a4::require(collision.insert(i,i+17),"Collision insert");
    for(unsigned i=0;i<400;++i){std::uint64_t v=0;a4::require(collision.find(i,v)&&v==i+17,"Collision lookup");}
    for(unsigned i=0;i<400;++i)a4::require(collision.erase(i),"Collision erase");
    a4::require(collision.snapshot_quiescent().empty(),"Collision final size");
}
static void contenders(std::size_t locks){
    a4::Table table(128,locks);const auto processors=cpus(4);std::vector<unsigned> inserts(processors.size()),erases(processors.size());
    a4::parallel(processors,[&](std::size_t id){for(unsigned i=0;i<512;++i)inserts[id]+=table.insert(i,a4::value(i));});
    unsigned n=0;for(auto v:inserts)n+=v;a4::require(n==512,"More than one successful insertion for one key");
    a4::parallel(processors,[&](std::size_t){for(unsigned i=0;i<512;++i){std::uint64_t v=0;a4::require(table.find(i,v)&&v==a4::value(i),"Shared lookup mismatch");}});
    a4::parallel(processors,[&](std::size_t id){for(unsigned i=0;i<512;++i)erases[id]+=table.erase(i);});
    n=0;for(auto v:erases)n+=v;a4::require(n==512&&table.snapshot_quiescent().empty(),"More than one successful erasure for one key");
}
static void owned(std::size_t locks,std::uint64_t seed){
    a4::Table table(512,locks);const auto processors=cpus(4);std::vector<std::unordered_map<std::uint64_t,std::uint64_t>> refs(processors.size());
    a4::parallel(processors,[&](std::size_t id){
        std::uint64_t rng=seed+id*0x9e3779b97f4a7c15ULL;auto& ref=refs[id];
        for(unsigned i=0;i<4000;++i){
            const auto k=id*512+a4::random_next(rng)%512,v=a4::random_next(rng);const auto op=a4::random_next(rng)%3;
            if(op==0)a4::require(table.insert(k,v)==ref.emplace(k,v).second,"Concurrent private-key insert/reference mismatch");
            else if(op==1)a4::require(table.erase(k)==bool(ref.erase(k)),"Concurrent private-key erase/reference mismatch");
            else{std::uint64_t got=0;const auto it=ref.find(k);const bool found=table.find(k,got);a4::require(found==(it!=ref.end()),"Concurrent private-key find mismatch");if(found)a4::require(got==it->second,"Concurrent private-key value mismatch");}
        }
    });
    std::unordered_map<std::uint64_t,std::uint64_t> merged;for(const auto& ref:refs)merged.insert(ref.begin(),ref.end());equal(table,merged);
}
struct Action {unsigned kind,key;bool ok;};
static void shared(std::size_t locks,std::uint64_t seed){
    constexpr unsigned keys=512,steps=4000;a4::Table table(256,locks);const auto processors=cpus(4);
    std::vector<std::vector<Action>> logs(processors.size(),std::vector<Action>(steps));
    for(unsigned i=0;i<keys/2;++i)table.insert(i,a4::value(i));
    a4::parallel(processors,[&](std::size_t id){
        std::uint64_t rng=seed+id*0x9e3779b97f4a7c15ULL;
        for(auto& record:logs[id]){
            record.key=unsigned(a4::random_next(rng)%keys);record.kind=unsigned(a4::random_next(rng)%3);
            if(record.kind==0){std::uint64_t v=0;record.ok=table.find(record.key,v);if(record.ok)a4::require(v==a4::value(record.key),"Shared wrong value");}
            else if(record.kind==1)record.ok=table.insert(record.key,a4::value(record.key));else record.ok=table.erase(record.key);
        }
    });
    std::array<int,keys> expected{};std::fill(expected.begin(),expected.begin()+keys/2,1);
    for(const auto& log:logs)for(const auto& a:log)if(a.kind==1)expected[a.key]+=a.ok;else if(a.kind==2)expected[a.key]-=a.ok;
    std::unordered_map<std::uint64_t,std::uint64_t> ref;
    for(unsigned i=0;i<keys;++i){a4::require(expected[i]==0||expected[i]==1,"Shared per-key update balance");if(expected[i])ref.emplace(i,a4::value(i));}
    equal(table,ref);
}
struct History {unsigned thread,order,kind,key;std::uint64_t begin,end,value;bool ok;};
static int history(int argc,char**argv){
    if(argc!=6)throw std::invalid_argument("--history coarse|striped seed threads cpu-list");
    const std::string strategy=argv[2];a4::require(strategy=="coarse"||strategy=="striped","Unknown strategy");
    const auto seed=std::stoull(argv[3]);const auto threads=std::stoul(argv[4]);a4::require(threads>=1&&threads<=4,"History worker count");
    std::stringstream list(argv[5]);std::string token;std::vector<int> processors;while(std::getline(list,token,','))processors.push_back(std::stoi(token));a4::require(processors.size()==threads,"History CPU list");
    a4::Table table(4,strategy=="coarse"?1:4);table.insert(0,a4::value(0));
    std::atomic<std::uint64_t> clock{0};std::vector<History> logs(threads*4);
    a4::parallel(processors,[&](std::size_t id){
        std::uint64_t rng=seed+id*0x9e3779b97f4a7c15ULL;
        for(unsigned i=0;i<4;++i){auto& h=logs[id*4+i];h.thread=unsigned(id);h.order=i;h.key=unsigned(a4::random_next(rng)%4);h.kind=unsigned(a4::random_next(rng)%3);h.value=0;
            h.begin=clock.fetch_add(1);
            if(h.kind==0)h.ok=table.find(h.key,h.value);else if(h.kind==1)h.ok=table.insert(h.key,a4::value(h.key));else h.ok=table.erase(h.key);
            h.end=clock.fetch_add(1);
        }
    });
    std::cout<<"{\"initial\":[[0,"<<a4::value(0)<<"]],\"operations\":[";
    bool first=true;for(const auto& h:logs){if(!first)std::cout<<',';first=false;std::cout<<'['<<h.thread<<','<<h.order<<','<<h.kind<<','<<h.key<<','<<h.begin<<','<<h.end<<','<<h.ok<<','<<h.value<<']';}
    std::cout<<"],\"final\":[";first=true;for(const auto& e:table.snapshot_quiescent()){if(!first)std::cout<<',';first=false;std::cout<<'['<<e.key<<','<<e.value<<']';}std::cout<<"]}\n";return 0;
}
int main(int argc,char**argv){try{
    if(argc>1)return history(argc,argv);
    for(auto locks:{1U,64U}){for(unsigned seed=1;seed<=5;++seed){serial(locks,4320+seed);owned(locks,4320+seed);shared(locks,4320+seed);}contenders(locks);}
    std::cout<<"{\"status\":\"PASS\",\"serial_cases\":10,\"serial_steps_per_case\":20000,\"private_key_stress_cases\":10,\"shared_key_stress_cases\":10,\"steps_per_worker_stress_case\":4000,\"workers\":"<<cpus(4).size()<<",\"contended_insert_delete_cases\":2,\"collision_cases\":10}\n";
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
