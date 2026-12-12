#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <vector>

namespace a3 {
inline std::uint64_t mix(std::uint64_t z) {
    z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;
    z=(z^(z>>27))*0x94d049bb133111ebULL;
    return z^(z>>31);
}
inline std::uint64_t key(std::uint64_t ordinal,bool negative,std::uint64_t seed) {
    // mix is a bijection. Even/odd PREIMAGES give disjoint exact key domains.
    return mix((seed<<1)+(ordinal<<1)+std::uint64_t(negative));
}
inline std::uint64_t random_next(std::uint64_t& state) {
    state+=0x9e3779b97f4a7c15ULL;return mix(state);
}

class Packed {
public:
    std::size_t count=0;
    unsigned bits=0;
    std::uint64_t mask=0;
    std::vector<std::uint64_t> words;
    Packed()=default;
    Packed(std::size_t n,unsigned width):count(n),bits(width) {
        if(width<1||width>16)throw std::invalid_argument("Fingerprint width must be 1..16");
        mask=(1ULL<<bits)-1;
        words.assign((n*bits+63)/64+1,0); // one explicit sentinel word
    }
    std::uint16_t get(std::size_t i) const {
        const std::size_t bit=i*bits,w=bit/64;
        const unsigned shift=unsigned(bit%64);
        std::uint64_t value=words[w]>>shift;
        if(shift+bits>64)value|=words[w+1]<<(64-shift);
        return std::uint16_t(value&mask);
    }
    void set(std::size_t i,std::uint16_t value) {
        const std::size_t bit=i*bits,w=bit/64;
        const unsigned shift=unsigned(bit%64);
        const std::uint64_t v=std::uint64_t(value)&mask;
        words[w]=(words[w]&~(mask<<shift))|(v<<shift);
        if(shift+bits>64) {
            const std::uint64_t upper=mask>>(64-shift);
            words[w+1]=(words[w+1]&~upper)|(v>>(64-shift));
        }
    }
    std::size_t bytes()const{return words.capacity()*sizeof(std::uint64_t);}
};

class BlockedBloom {
public:
    struct alignas(64) Block { std::array<std::uint64_t,8> word{}; };
    std::uint64_t seed;
    unsigned hashes;
    std::size_t inserted=0;
    std::vector<Block> blocks;
    BlockedBloom(std::size_t n,double target,std::uint64_t s):seed(s) {
        if(!n||!(target>0&&target<1))throw std::invalid_argument("Invalid Bloom sizing");
        const double desired=-double(n)*std::log(target)/(std::log(2)*std::log(2))*1.30;
        blocks.resize(std::max<std::size_t>(1,std::size_t(std::ceil(desired/512))));
        hashes=unsigned(std::clamp<long>(std::lround(double(blocks.size()*512)/n*std::log(2)),1,16));
    }
    std::array<std::uint64_t,3> location(std::uint64_t x)const {
        const auto h=mix(x^seed);
        return {mix(h^0x243f6a8885a308d3ULL)%blocks.size(),mix(h^0x13198a2e03707344ULL)&511,
                (mix(h^0xa4093822299f31d0ULL)&511)|1};
    }
    bool insert(std::uint64_t x) {
        const auto loc=location(x);auto& block=blocks[loc[0]];
        for(unsigned j=0;j<hashes;++j){const unsigned pos=unsigned((loc[1]+j*loc[2])&511);block.word[pos/64]|=1ULL<<(pos%64);}
        ++inserted;return true;
    }
    bool contains(std::uint64_t x)const {
        const auto loc=location(x);const auto& block=blocks[loc[0]];
        for(unsigned j=0;j<hashes;++j){const unsigned pos=unsigned((loc[1]+j*loc[2])&511);if(!(block.word[pos/64]&(1ULL<<(pos%64))))return false;}
        return true;
    }
    bool erase_known_present(std::uint64_t){throw std::logic_error("Blocked Bloom does not support deletion");}
    std::size_t payload_bytes()const{return blocks.capacity()*sizeof(Block);}
    std::size_t owned_bytes()const{return sizeof(*this)+payload_bytes();}
};

class XorFilter {
public:
    struct Peel {std::uint64_t hash;std::uint32_t slot;};
    std::uint64_t seed=0;
    std::size_t segment=0;
    unsigned bits=0,build_attempts=0;
    std::size_t build_aux_bytes=0;
    bool ready=false;
    Packed data;
    XorFilter(std::size_t n,unsigned width):segment(std::max<std::size_t>(1,(std::size_t(std::ceil(1.30*n))+32+2)/3)),bits(width),data(3*segment,width){}
    std::array<std::uint32_t,3> locations(std::uint64_t h)const {
        return {std::uint32_t(mix(h^0x243f6a8885a308d3ULL)%segment),
            std::uint32_t(segment+mix(h^0x13198a2e03707344ULL)%segment),
            std::uint32_t(2*segment+mix(h^0xa4093822299f31d0ULL)%segment)};
    }
    std::uint16_t fingerprint(std::uint64_t h)const{return std::uint16_t(mix(h^0x082efa98ec4e6c89ULL)&data.mask);}
    // The input contract is a set of distinct keys. The benchmark generator
    // guarantees uniqueness. Duplicate/non-peelable input fails after 32 tries.
    bool build(const std::vector<std::uint64_t>& keys,std::uint64_t initial_seed) {
        ready=false;build_attempts=0;
        std::vector<std::uint32_t> degree(data.count),queue;
        std::vector<std::uint64_t> xors(data.count);
        std::vector<Peel> stack;
        queue.reserve(data.count);stack.reserve(keys.size());
        build_aux_bytes=degree.capacity()*4+xors.capacity()*8+queue.capacity()*4+stack.capacity()*sizeof(Peel);
        for(unsigned attempt=0;attempt<32;++attempt) {
            ++build_attempts;seed=mix(initial_seed+0x9e3779b97f4a7c15ULL*(attempt+1));
            std::fill(degree.begin(),degree.end(),0);std::fill(xors.begin(),xors.end(),0);queue.clear();stack.clear();
            for(const auto k:keys){const auto h=mix(k^seed);for(auto slot:locations(h)){++degree[slot];xors[slot]^=h;}}
            for(std::size_t i=0;i<data.count;++i)if(degree[i]==1)queue.push_back(std::uint32_t(i));
            for(std::size_t head=0;head<queue.size();++head) {
                const auto slot=queue[head];if(degree[slot]!=1)continue;
                const auto h=xors[slot];stack.push_back({h,slot});
                for(auto other:locations(h)) {
                    if(degree[other]==0)throw std::runtime_error("XOR peeling degree invariant");
                    --degree[other];xors[other]^=h;
                    if(degree[other]==1)queue.push_back(other);
                }
            }
            if(stack.size()!=keys.size())continue;
            std::fill(data.words.begin(),data.words.end(),0);
            for(auto it=stack.rbegin();it!=stack.rend();++it) {
                auto f=fingerprint(it->hash);for(auto slot:locations(it->hash))f^=data.get(slot);
                data.set(it->slot,f);
            }
            ready=true;return true;
        }
        return false;
    }
    bool contains(std::uint64_t x)const {
        if(!ready)throw std::logic_error("XOR queried before successful construction");
        const auto h=mix(x^seed);const auto loc=locations(h);
        return std::uint16_t(data.get(loc[0])^data.get(loc[1])^data.get(loc[2]))==fingerprint(h);
    }
    bool insert(std::uint64_t){throw std::logic_error("XOR filter is static");}
    bool erase_known_present(std::uint64_t){throw std::logic_error("XOR filter is static");}
    std::size_t payload_bytes()const{return data.bytes();}
    std::size_t owned_bytes()const{return sizeof(*this)+payload_bytes();}
};

class CuckooFilter {
public:
    struct Change {std::size_t slot;std::uint16_t previous;};
    static constexpr unsigned max_kicks=500;
    std::uint64_t seed,rng;
    std::size_t buckets,inserted=0;
    unsigned bits;
    std::uint64_t attempts=0,failures=0,relocations=0;
    unsigned max_relocations=0;
    std::array<std::uint64_t,6> relocation_hist{}; // 0,1,2-7,8-31,32-127,128-500
    Packed data;
    CuckooFilter(std::size_t capacity,unsigned width,std::uint64_t s):seed(s),rng(s^0x452821e638d01377ULL),buckets(capacity/4),bits(width),data(capacity,width) {
        if(capacity<4||(capacity&(capacity-1)))throw std::invalid_argument("Cuckoo capacity must be a power of two >=4");
    }
    static std::size_t capacity_for(std::size_t n,double load_hint) {
        if(!n||!std::isfinite(load_hint)||load_hint<=0||load_hint>=1)throw std::invalid_argument("Invalid Cuckoo sizing");
        std::size_t capacity=4;const auto need=std::size_t(std::ceil(n/load_hint));
        while(capacity<need)capacity*=2;
        return capacity;
    }
    std::uint16_t fingerprint(std::uint64_t h)const{return std::uint16_t(1+mix(h^0x082efa98ec4e6c89ULL)%data.mask);}
    std::size_t alternate(std::size_t i,std::uint16_t fp)const {
        auto delta=mix(std::uint64_t(fp)^0xbe5466cf34e90c6cULL)&(buckets-1);
        if(!delta&&buckets>1)delta=1;
        return i^delta;
    }
    std::array<std::size_t,3> location(std::uint64_t x)const {
        const auto h=mix(x^seed);const auto fp=fingerprint(h);const auto first=mix(h^0x243f6a8885a308d3ULL)&(buckets-1);
        return {first,alternate(first,fp),fp};
    }
    bool contains(std::uint64_t x)const {
        const auto loc=location(x);
        for(unsigned s=0;s<4;++s)if(data.get(loc[0]*4+s)==loc[2]||data.get(loc[1]*4+s)==loc[2])return true;
        return false;
    }
    void finish(unsigned kicks,bool ok) {
        relocations+=kicks;max_relocations=std::max(max_relocations,kicks);
        ++relocation_hist[kicks==0?0:kicks==1?1:kicks<8?2:kicks<32?3:kicks<128?4:5];
        if(ok)++inserted;else ++failures;
    }
    bool insert(std::uint64_t x) {
        ++attempts;const auto loc=location(x);auto fp=std::uint16_t(loc[2]);
        // Never skip insertion merely because contains(x) is true. Different
        // keys can share a fingerprint and need separate multiplicity entries.
        for(auto bucket:{loc[0],loc[1]})for(unsigned slot=0;slot<4;++slot)
            if(data.get(bucket*4+slot)==0){data.set(bucket*4+slot,fp);finish(0,true);return true;}
        std::array<Change,max_kicks> journal;
        std::size_t used=0,bucket=(random_next(rng)&1)?loc[0]:loc[1];
        for(unsigned kick=0;kick<max_kicks;++kick) {
            const auto slot=bucket*4+(random_next(rng)&3);const auto previous=data.get(slot);
            journal[used++]={slot,previous};data.set(slot,fp);fp=previous;bucket=alternate(bucket,fp);
            for(unsigned free_slot=0;free_slot<4;++free_slot)if(data.get(bucket*4+free_slot)==0) {
                data.set(bucket*4+free_slot,fp);finish(kick+1,true);return true;
            }
        }
        // Reverse EVERY mutation, including repeated visits to a slot.
        while(used){--used;data.set(journal[used].slot,journal[used].previous);}
        finish(max_kicks,false);return false;
    }
    // PRECONDITION: the exact set/multiset says this insertion is live. An
    // approximate contains-positive is NOT authorization to erase a key.
    bool erase_known_present(std::uint64_t x) {
        const auto loc=location(x);
        for(auto bucket:{loc[0],loc[1]})for(unsigned slot=0;slot<4;++slot)
            if(data.get(bucket*4+slot)==loc[2]){data.set(bucket*4+slot,0);--inserted;return true;}
        return false;
    }
    void reset_statistics(){attempts=failures=relocations=0;max_relocations=0;relocation_hist.fill(0);}
    double load()const{return double(inserted)/data.count;}
    std::size_t payload_bytes()const{return data.bytes();}
    std::size_t owned_bytes()const{return sizeof(*this)+payload_bytes();}
};
}
