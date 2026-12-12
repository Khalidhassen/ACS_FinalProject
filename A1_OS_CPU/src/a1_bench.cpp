#define _GNU_SOURCE 1
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <string>
#include <thread>
#include <vector>
#include <sched.h>
#include <sys/resource.h>
#include <time.h>

constexpr uint64_t A=6364136223846793005ULL, C=1442695040888963407ULL;
// Closed-form affine composition modulo 2^64: O(log n) reference.
uint64_t reference(uint64_t state, uint64_t n) {
    uint64_t am=1, ac=0, m=A, c=C;
    while(n) {
        if(n&1) { ac=ac*m+c; am*=m; }
        c=(m+1)*c; m*=m; n>>=1;
    }
    return am*state+ac;
}
double cpu_now() {
    timespec t{};
    if(clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t)!=0) std::abort();
    return t.tv_sec+t.tv_nsec*1e-9;
}
uint64_t number(const char *s) {
    std::string str(s);
    if(str.empty()||str.find_first_not_of("0123456789")!=std::string::npos)
        throw std::invalid_argument("expected a nonnegative integer");
    return std::stoull(str);
}
struct Result {uint64_t value=0, n=0;int first=-1,last=-1;};
int main(int argc,char **argv) {
    if(argc!=3) {std::cerr<<"Usage: a1_bench threads total_iterations\n";return 2;}
    unsigned threads;uint64_t total;
    try {auto n=number(argv[1]);total=number(argv[2]);if(n<1||n>64||total<n||total>1000000000000ULL)throw std::invalid_argument("range");threads=unsigned(n);}
    catch(...) {std::cerr<<"Invalid arguments\n";return 2;}
    std::vector<Result> results(threads);std::vector<std::thread> workers;
    std::atomic<unsigned> ready{0};std::atomic<bool> go{false};
    // Preallocate and warm up before the timed region. Nothing is shared in the hot loop.
    for(unsigned t=0;t<threads;t++) workers.emplace_back([&,t]{
        Result local;local.n=total/threads+(t<total%threads);
        uint64_t seed=0x123456789abcdef0ULL+t, x=seed;
        for(unsigned k=0;k<10000;k++)x=x*A+C;
        if(x!=reference(seed,10000))std::abort();
        ready.fetch_add(1,std::memory_order_release);
        while(!go.load(std::memory_order_acquire))std::this_thread::yield();
        x=seed;local.first=sched_getcpu();
        for(uint64_t k=0;k<local.n;k++) x=x*A+C;
        local.last=sched_getcpu();local.value=x;results[t]=local;
    });
    while(ready.load(std::memory_order_acquire)!=threads)std::this_thread::yield();
    rusage before{},after{};getrusage(RUSAGE_SELF,&before);
    double cpu0=cpu_now();auto start=std::chrono::steady_clock::now();
    go.store(true,std::memory_order_release);
    for(auto &worker:workers)worker.join();
    auto end=std::chrono::steady_clock::now();double cpu=cpu_now()-cpu0;
    getrusage(RUSAGE_SELF,&after);
    double wall=std::chrono::duration<double>(end-start).count();
    bool correct=true;uint64_t checksum=0;
    for(unsigned t=0;t<threads;t++) {correct &= results[t].value==reference(0x123456789abcdef0ULL+t,results[t].n);checksum^=results[t].value;}
    std::cout.precision(12);
    std::cout<<"{\"threads\":"<<threads<<",\"total_iterations\":"<<total
       <<",\"wall_seconds\":"<<wall<<",\"process_cpu_seconds\":"<<cpu
       <<",\"iterations_per_second\":"<<total/wall<<",\"cpu_seconds_per_wall_second\":"<<cpu/wall
       <<",\"voluntary_context_switches\":"<<after.ru_nvcsw-before.ru_nvcsw
       <<",\"involuntary_context_switches\":"<<after.ru_nivcsw-before.ru_nivcsw
       <<",\"checksum\":\""<<checksum<<"\",\"correctness\":\""<<(correct?"PASS":"FAIL")<<"\",\"worker_cpu_endpoints\":[";
    for(unsigned t=0;t<threads;t++){if(t)std::cout<<',';std::cout<<'['<<results[t].first<<','<<results[t].last<<']';}
    std::cout<<"]}\n";return correct?0:1;
}
