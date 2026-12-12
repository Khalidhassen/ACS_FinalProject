#include "filters.hpp"
#include <iostream>
#include <string>
#include <unordered_set>

static void check(bool value,const char* message){if(!value)throw std::runtime_error(message);}
template<class F>static void throws(F body){bool rejected=false;try{body();}catch(const std::logic_error&){rejected=true;}check(rejected,"Unsupported operation did not reject");}
int main(){try{
    std::uint64_t rng=4320;std::size_t packed_checks=0,rollback_checks=0;
    for(unsigned bits=1;bits<=16;++bits){
        a3::Packed packed(513,bits);std::vector<std::uint16_t> ref(513);
        for(unsigned round=0;round<1000;++round){
            auto pos=a3::random_next(rng)%ref.size();auto value=std::uint16_t(a3::random_next(rng)&packed.mask);
            packed.set(pos,value);ref[pos]=value;
            for(std::size_t i=0;i<ref.size();++i){check(packed.get(i)==ref[i],"Packed bit boundary corrupted");++packed_checks;}
        }
    }
    a3::BlockedBloom bloom(1000,.01,17);
    for(std::uint64_t k=0;k<1000;++k)bloom.insert(a3::key(k,false,4320));
    for(std::uint64_t k=0;k<1000;++k)check(bloom.contains(a3::key(k,false,4320)),"Bloom false negative");
    std::vector<std::uint64_t> before;for(auto b:bloom.blocks)for(auto w:b.word)before.push_back(w);
    bloom.insert(a3::key(7,false,4320));std::size_t wi=0;
    for(auto b:bloom.blocks)for(auto w:b.word)check(w==before[wi++],"Bloom duplicate changed bitset");
    check(reinterpret_cast<std::uintptr_t>(bloom.blocks.data())%64==0,"Bloom block not cache-line aligned");
    throws([&](){bloom.erase_known_present(1);});
    std::vector<std::uint64_t> keys;for(std::size_t i=0;i<10000;++i)keys.push_back(a3::key(i,false,4320));
    for(unsigned bits:{5,7,8,10,12,16}) {
        a3::XorFilter f(keys.size(),bits);check(f.build(keys,4320),"XOR build failed on unique keys");
        for(auto k:keys)check(f.contains(k),"XOR false negative");
        throws([&](){f.insert(1);});throws([&](){f.erase_known_present(1);});
    }
    a3::XorFilter duplicate(2,12);check(!duplicate.build({7,7},17),"Duplicate XOR input was accepted unexpectedly");
    check(duplicate.build_attempts==32,"XOR failed-build retry bound changed");throws([&](){duplicate.contains(7);});
    check(duplicate.build({7,8},17),"XOR did not recover after failed build");
    for(unsigned bits:{8,12,16}) {
        a3::CuckooFilter f(512,bits,29);std::vector<std::uint64_t> live;
        std::uint64_t next=0;
        for(unsigned step=0;step<6000;++step) {
            const bool insert=step<1024||live.empty()||(a3::random_next(rng)&1);
            if(insert){
                const auto k=a3::key(next++,false,4320);const auto snapshot=f.data.words;const auto count=f.inserted;
                if(f.insert(k))live.push_back(k);
                else{check(f.data.words==snapshot&&f.inserted==count,"Failed insert did not roll back exact payload");++rollback_checks;}
            }else{
                const auto pos=a3::random_next(rng)%live.size();check(f.erase_known_present(live[pos]),"Known-live Cuckoo erase failed");live[pos]=live.back();live.pop_back();
            }
            check(f.inserted==live.size(),"Cuckoo multiplicity invariant");
            if(step%31==0)for(auto k:live)check(f.contains(k),"Cuckoo update caused false negative");
        }
        for(auto k:live)check(f.contains(k),"Cuckoo final false negative");
        std::size_t occupied=0;for(std::size_t i=0;i<f.data.count;++i)occupied+=f.data.get(i)!=0;
        check(occupied==live.size(),"Occupied slot count incorrect");
        for(std::size_t i=0;i<f.buckets;++i)for(std::uint16_t fp:{1,2,7,15})check(f.alternate(f.alternate(i,fp),fp)==i,"Alternate bucket is not an involution");
    }
    check(rollback_checks>0,"No failure paths tested");
    // Two keys with the same fingerprint and candidate pair must retain two
    // multiplicity entries. Deleting one then leaves the other present.
    a3::CuckooFilter collision(4,2,31);std::uint64_t first=1,second=2;
    while(collision.location(first)[2]!=collision.location(second)[2])++second;
    check(collision.insert(first)&&collision.insert(second)&&collision.inserted==2,"Collision was incorrectly deduplicated");
    check(collision.erase_known_present(first)&&collision.inserted==1&&collision.contains(second),"Collision multiplicity lost after delete");
    // Documented MISUSE witness: deleting an absent false positive can remove
    // the only fingerprint of a true member. The actual workload uses an exact ledger.
    a3::CuckooFilter misuse(4,2,31);check(misuse.insert(first),"Misuse setup failed");
    check(misuse.contains(second),"False-positive deletion witness not found");
    check(misuse.erase_known_present(second)&&!misuse.contains(first),"Unsafe-delete witness did not expose risk");
    throws([&](){a3::CuckooFilter invalid(7,8,0);});
    throws([&](){a3::Packed invalid(10,0);});
    throws([&](){a3::CuckooFilter::capacity_for(10,0);});
    std::cout<<"{\"status\":\"PASS\",\"packed_reference_checks\":"<<packed_checks<<",\"failed_inserts_rolled_back\":"<<rollback_checks
        <<",\"cuckoo_stress_steps\":18000,\"xor_widths_checked\":[5,7,8,10,12,16],\"false_positive_delete_misuse_witness\":true,\"collision_multiplicity_checked\":true,\"xor_duplicate_failure_bounded\":true}\n";
    return 0;
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
