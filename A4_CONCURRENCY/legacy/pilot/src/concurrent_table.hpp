#pragma once
#include <algorithm>
#include <cstdint>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <utility>
#include <vector>

namespace a4 {
inline std::uint64_t mix(std::uint64_t x) {
    x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;
    return x^(x>>31);
}
inline std::uint64_t random_next(std::uint64_t& s){s+=0x9e3779b97f4a7c15ULL;return mix(s);}
inline std::uint64_t key(std::size_t ordinal,std::uint64_t seed){return mix(ordinal^seed);}
inline std::uint64_t value(std::uint64_t k){return mix(k^0x243f6a8885a308d3ULL);}
inline std::size_t buckets_for(std::size_t n){std::size_t b=4;while(b<(n+1)/2)b*=2;return b;}
struct Entry {std::uint64_t key,value;};
struct alignas(64) Lock {std::mutex mutex;};

// Fixed outer bucket directory. Every bucket maps to exactly one mutex.
// There is no lock-free read, concurrent rehash, global mutable size counter,
// pointer escape, or user-visible reference into a resizable inner vector.
class Table {
    std::vector<std::vector<Entry>> buckets_;
    std::unique_ptr<Lock[]> locks_;
    std::size_t lock_count_;
    std::size_t bucket(std::uint64_t k)const{return mix(k)&(buckets_.size()-1);}
public:
    Table(std::size_t buckets,std::size_t locks):buckets_(buckets),locks_(new Lock[locks]),lock_count_(locks){
        if(buckets<1||(buckets&(buckets-1))||locks<1||(locks&(locks-1))||locks>buckets)
            throw std::invalid_argument("Bucket/lock counts must be powers of two; locks <= buckets");
    }
    bool insert(std::uint64_t k,std::uint64_t v){
        const auto b=bucket(k);std::lock_guard<std::mutex> guard(locks_[b&(lock_count_-1)].mutex);
        auto& items=buckets_[b];
        for(const auto& e:items)if(e.key==k)return false; // insert-if-absent
        items.push_back({k,v});return true;
    }
    bool find(std::uint64_t k,std::uint64_t& v){
        const auto b=bucket(k);std::lock_guard<std::mutex> guard(locks_[b&(lock_count_-1)].mutex);
        for(const auto& e:buckets_[b])if(e.key==k){v=e.value;return true;}
        return false;
    }
    bool erase(std::uint64_t k){
        const auto b=bucket(k);std::lock_guard<std::mutex> guard(locks_[b&(lock_count_-1)].mutex);
        auto& items=buckets_[b];
        for(std::size_t i=0;i<items.size();++i)if(items[i].key==k){items[i]=items.back();items.pop_back();return true;}
        return false;
    }
    // ONLY after all workers join. No concurrent snapshot/iteration contract.
    std::vector<Entry> snapshot_quiescent()const{
        std::vector<Entry> all;
        for(std::size_t b=0;b<buckets_.size();++b)for(const auto& e:buckets_[b]){
            if(bucket(e.key)!=b)throw std::runtime_error("Wrong bucket invariant");
            all.push_back(e);
        }
        std::sort(all.begin(),all.end(),[](const Entry&a,const Entry&b){return a.key<b.key;});
        for(std::size_t i=1;i<all.size();++i)if(all[i-1].key==all[i].key)throw std::runtime_error("Duplicate stored key");
        return all;
    }
    std::size_t lock_count()const{return lock_count_;}
    std::size_t bucket_count()const{return buckets_.size();}
    std::size_t lock_bytes()const{return lock_count_*sizeof(Lock);}
};
}
