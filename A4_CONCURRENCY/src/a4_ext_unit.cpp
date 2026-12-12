#include "concurrent_table.hpp"
#include <iostream>
#include <unordered_map>
#include "runtime.hpp"

static void equal(a4::Table& table,const std::unordered_map<std::uint64_t,std::uint64_t>& reference){
    const auto snapshot=table.snapshot_quiescent();a4::require(snapshot.size()==reference.size(),"Extended size mismatch");
    for(const auto& e:snapshot){const auto it=reference.find(e.key);a4::require(it!=reference.end()&&it->second==e.value,"Extended key/value mismatch");}
}
struct Action{unsigned key,kind;bool ok;};
int main(){try{
    auto cpus=a4::allowed_cpus();cpus.resize(std::min<std::size_t>(16,cpus.size()));const auto threads=cpus.size();
    a4::require(threads>=2,"Extended stress needs two guest CPUs");
    for(auto locks:{1U,64U}){
        // Many threads compete to insert and erase exactly the same keys.
        a4::Table contested(2048,locks);std::vector<unsigned> inserted(threads),erased(threads);
        a4::parallel(cpus,[&](std::size_t id){for(unsigned k=0;k<4096;++k)inserted[id]+=contested.insert(k,a4::value(k));});
        unsigned total=0;for(auto x:inserted)total+=x;a4::require(total==4096,"Extended duplicate inserts");
        a4::parallel(cpus,[&](std::size_t id){for(unsigned k=0;k<4096;++k)erased[id]+=contested.erase(k);});
        total=0;for(auto x:erased)total+=x;a4::require(total==4096&&contested.snapshot_quiescent().empty(),"Extended duplicate erases");
        // Shared-key accepted-operation balances and successful-read values.
        constexpr unsigned keys=2048,steps=8000;a4::Table shared(2048,locks);
        for(unsigned k=0;k<keys/2;++k)shared.insert(k,a4::value(k));
        std::vector<std::vector<Action>> logs(threads,std::vector<Action>(steps));
        a4::parallel(cpus,[&](std::size_t id){
            std::uint64_t rng=6320+id*0x9e3779b97f4a7c15ULL;
            for(auto& a:logs[id]){a.key=unsigned(a4::random_next(rng)%keys);a.kind=unsigned(a4::random_next(rng)%3);
                if(a.kind==0){std::uint64_t v=0;a.ok=shared.find(a.key,v);if(a.ok)a4::require(v==a4::value(a.key),"Extended shared find value");}
                else if(a.kind==1)a.ok=shared.insert(a.key,a4::value(a.key));else a.ok=shared.erase(a.key);
            }
        });
        std::vector<int> live(keys);std::fill(live.begin(),live.begin()+keys/2,1);
        for(const auto& log:logs)for(const auto& a:log)if(a.kind==1)live[a.key]+=a.ok;else if(a.kind==2)live[a.key]-=a.ok;
        std::unordered_map<std::uint64_t,std::uint64_t> reference;
        for(unsigned k=0;k<keys;++k){a4::require(live[k]==0||live[k]==1,"Extended shared per-key balance");if(live[k])reference.emplace(k,a4::value(k));}equal(shared,reference);
        // Private ownership allows exact concurrent return validation, not just final size.
        a4::Table owned(16384,locks);std::vector<std::unordered_map<std::uint64_t,std::uint64_t>> refs(threads);
        a4::parallel(cpus,[&](std::size_t id){
            std::uint64_t rng=4320+id*0x9e3779b97f4a7c15ULL;auto& ref=refs[id];
            for(unsigned i=0;i<6000;++i){const auto k=id*1024+a4::random_next(rng)%1024,v=a4::random_next(rng);const auto op=a4::random_next(rng)%3;
                if(op==0)a4::require(owned.insert(k,v)==ref.emplace(k,v).second,"Extended private insert return");
                else if(op==1)a4::require(owned.erase(k)==bool(ref.erase(k)),"Extended private erase return");
                else{std::uint64_t got=0;const auto it=ref.find(k);const bool found=owned.find(k,got);a4::require(found==(it!=ref.end()),"Extended private find return");if(found)a4::require(got==it->second,"Extended private value");}
            }
        });
        reference.clear();for(const auto& ref:refs)reference.insert(ref.begin(),ref.end());equal(owned,reference);
    }
    std::cout<<"{\"status\":\"PASS\",\"workers\":"<<threads<<",\"strategies\":2,\"shared_steps_per_worker\":8000,\"private_steps_per_worker\":6000,\"duplicate_keys\":4096,\"all_joins_and_snapshots_checked\":true}\n";
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
