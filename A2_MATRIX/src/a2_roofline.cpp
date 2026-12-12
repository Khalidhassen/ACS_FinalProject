#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <immintrin.h>
#include <iostream>
#include <omp.h>
#include <sched.h>
#include <stdexcept>
#include <string>
#include <vector>

static std::uint64_t integer(const char *arg,std::uint64_t low,std::uint64_t high) {
    const std::string s(arg); std::uint64_t v=0;
    auto r=std::from_chars(s.data(),s.data()+s.size(),v);
    if(r.ec!=std::errc()||r.ptr!=s.data()+s.size()||v<low||v>high) throw std::runtime_error("Invalid integer");
    return v;
}
static std::vector<int> affinity() {
    cpu_set_t mask; CPU_ZERO(&mask);
    if(sched_getaffinity(0,sizeof(mask),&mask))throw std::runtime_error("Affinity query failed");
    std::vector<int> a;
    for(int i=0;i<CPU_SETSIZE;++i)if(CPU_ISSET(i,&mask))a.push_back(i);
    return a;
}
static void array(const std::vector<int>& values) {
    std::cout<<'[';for(std::size_t i=0;i<values.size();++i){if(i)std::cout<<',';std::cout<<values[i];}std::cout<<']';
}
// Eight independent recurrences, each using an explicit multiply then add.
// Each iteration executes 8 accumulators * 8 lanes * 2 FLOPs = 128 FLOPs.
__attribute__((noinline,noipa)) static double compute(std::uint64_t iterations,int tid) {
    const __m256 mul=_mm256_set1_ps(0.999999940395355224609375f);
    const __m256 add=_mm256_set1_ps(0.000000059604644775390625f);
    __m256 a0=_mm256_set1_ps(1.125f+tid),a1=_mm256_set1_ps(1.25f+tid);
    __m256 a2=_mm256_set1_ps(1.375f+tid),a3=_mm256_set1_ps(1.5f+tid);
    __m256 a4=_mm256_set1_ps(1.625f+tid),a5=_mm256_set1_ps(1.75f+tid);
    __m256 a6=_mm256_set1_ps(1.875f+tid),a7=_mm256_set1_ps(2.0f+tid);
    for(std::uint64_t r=0;r<iterations;++r) {
        a0=_mm256_add_ps(_mm256_mul_ps(a0,mul),add);a1=_mm256_add_ps(_mm256_mul_ps(a1,mul),add);
        a2=_mm256_add_ps(_mm256_mul_ps(a2,mul),add);a3=_mm256_add_ps(_mm256_mul_ps(a3,mul),add);
        a4=_mm256_add_ps(_mm256_mul_ps(a4,mul),add);a5=_mm256_add_ps(_mm256_mul_ps(a5,mul),add);
        a6=_mm256_add_ps(_mm256_mul_ps(a6,mul),add);a7=_mm256_add_ps(_mm256_mul_ps(a7,mul),add);
    }
    alignas(32) float lanes[64];
    _mm256_store_ps(lanes,a0);_mm256_store_ps(lanes+8,a1);_mm256_store_ps(lanes+16,a2);_mm256_store_ps(lanes+24,a3);
    _mm256_store_ps(lanes+32,a4);_mm256_store_ps(lanes+40,a5);_mm256_store_ps(lanes+48,a6);_mm256_store_ps(lanes+56,a7);
    double checksum=0;for(float v:lanes)checksum+=v;
    return checksum;
}
__attribute__((noinline,noipa)) static void bandwidth(const float *a,const float *b,float *c,std::size_t begin,std::size_t end) {
    std::size_t i=begin;
    for(;i+8<=end;i+=8)_mm256_storeu_ps(c+i,_mm256_add_ps(_mm256_loadu_ps(a+i),_mm256_loadu_ps(b+i)));
    for(;i<end;++i)c[i]=a[i]+b[i];
}
static int run(int argc,char **argv) {
    if(argc!=5)throw std::runtime_error("Usage: a2_roofline bandwidth|compute elements_or_iterations repetitions threads");
    const std::string kind=argv[1];
    if(kind!="bandwidth"&&kind!="compute")throw std::runtime_error("Unknown probe kind");
    const std::uint64_t n=integer(argv[2],1,kind=="bandwidth"?67108864ULL:1000000000ULL);
    const std::uint64_t reps=integer(argv[3],1,10000);
    const int threads=int(integer(argv[4],1,64));
    omp_set_dynamic(0);
    std::vector<float>a,b,c;
    if(kind=="bandwidth") {
        a.resize(n);b.resize(n);c.resize(n);
        for(std::uint64_t i=0;i<n;++i){a[i]=float(int(i%17)-8)*.25f;b[i]=float(int(i%13)-6)*.5f;}
    }
    std::vector<double> checksums(threads,0);
    std::vector<std::vector<int>> masks(threads);
    std::vector<int> cpus(threads,-1);
    int actual=1;
    auto work=[&](int tid) {
        if(kind=="compute") checksums[tid]=compute(n,tid);
        else bandwidth(a.data(),b.data(),c.data(),n*tid/threads,n*(tid+1)/threads);
    };
    auto pass=[&](bool capture) {
        if(threads==1){if(capture){masks[0]=affinity();cpus[0]=sched_getcpu();}work(0);}
        else {
#pragma omp parallel num_threads(threads)
            {
                const int tid=omp_get_thread_num();
#pragma omp single
                actual=omp_get_num_threads();
                if(capture){masks[tid]=affinity();cpus[tid]=sched_getcpu();}
                work(tid);
            }
        }
    };
    pass(true);
    if(actual!=threads)throw std::runtime_error("Thread count mismatch");
    const double start=omp_get_wtime();
    for(std::uint64_t r=0;r<reps;++r)pass(false);
    const double elapsed=omp_get_wtime()-start;
    double checksum=0;
    if(kind=="bandwidth") {
        for(std::size_t i=0;i<n;++i){if(c[i]!=a[i]+b[i])throw std::runtime_error("Bandwidth output incorrect");checksum+=c[i];}
    }else {
        for(int t=0;t<threads;++t){if(!std::isfinite(checksums[t])||checksums[t]<64||checksums[t]>64*(t+2))throw std::runtime_error("Compute range check failed");checksum+=checksums[t];}
    }
    const double flops=kind=="compute"?128.0*n*threads:double(n);
    std::cout<<std::setprecision(17)<<"{\"kind\":\""<<kind<<"\",\"n\":"<<n<<",\"repetitions\":"<<reps
        <<",\"threads\":"<<threads<<",\"actual_threads\":"<<actual<<",\"wall_seconds\":"<<elapsed
        <<",\"seconds_per_pass\":"<<elapsed/reps<<",\"flops_per_pass\":"<<flops<<",\"gflops\":"<<flops*reps/elapsed/1e9
        <<",\"useful_bytes_per_pass\":"<<(kind=="bandwidth"?12ULL*n:0)
        <<",\"useful_gb_s\":"<<(kind=="bandwidth"?12.0*n*reps/elapsed/1e9:0)
        <<",\"working_set_bytes\":"<<(kind=="bandwidth"?12ULL*n:0)<<",\"checksum\":"<<checksum<<",\"thread_cpus\":";
    array(cpus);std::cout<<",\"thread_affinities\":[";
    for(int t=0;t<threads;++t){if(t)std::cout<<',';array(masks[t]);}
    std::cout<<"],\"correctness\":\"PASS\",\"check_scope\":\""<<(kind=="bandwidth"?"all output elements":"finite range, small cases separately checked by Python")<<"\"}\n";
    return 0;
}
int main(int argc,char **argv){try{return run(argc,argv);}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
