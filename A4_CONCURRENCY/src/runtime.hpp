#pragma once
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <atomic>
#include <chrono>
#include <cerrno>
#include <semaphore.h>
#include <system_error>
#include <exception>
#include <functional>
#include <mutex>
#include <sched.h>
#include <sstream>
#include <string>
#include <sys/resource.h>
#include <thread>
#include <time.h>
#include <vector>

namespace a4 {
using Clock=std::chrono::steady_clock;
inline double cpu_seconds(){timespec t{};if(clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t))throw std::runtime_error("CPU clock failed");return t.tv_sec+t.tv_nsec*1e-9;}
inline std::vector<int> allowed_cpus(){
    cpu_set_t mask;CPU_ZERO(&mask);if(sched_getaffinity(0,sizeof(mask),&mask))throw std::runtime_error("Affinity query failed");
    std::vector<int> cpus;for(int i=0;i<CPU_SETSIZE;++i)if(CPU_ISSET(i,&mask))cpus.push_back(i);return cpus;
}
inline void pin(int cpu){
    cpu_set_t mask;CPU_ZERO(&mask);CPU_SET(cpu,&mask);
    if(sched_setaffinity(0,sizeof(mask),&mask)||allowed_cpus()!=std::vector<int>{cpu})throw std::runtime_error("Worker pinning failed");
}
struct Run {
    double wall=0,cpu=0;
    long voluntary=0,involuntary=0,minor_faults=0;
    std::vector<double> worker_seconds;
    std::vector<int> actual_cpus;
};
// POSIX semaphores avoid glibc condition-variable internal signal paths.
// Each worker posts ready once, consumes one start token, and posts done once.
// Thread creation/pinning/ready wait/joins remain outside the batch timer.
// The timed batch includes posting start tokens, work, and waiting for done.
class Semaphore {
    sem_t semaphore_;
public:
    Semaphore(){if(sem_init(&semaphore_,0,0))throw std::system_error(errno,std::generic_category(),"sem_init");}
    Semaphore(const Semaphore&)=delete;
    Semaphore& operator=(const Semaphore&)=delete;
    ~Semaphore(){sem_destroy(&semaphore_);}
    void post(){if(sem_post(&semaphore_))throw std::system_error(errno,std::generic_category(),"sem_post");}
    void wait(){
        while(sem_wait(&semaphore_))if(errno!=EINTR)throw std::system_error(errno,std::generic_category(),"sem_wait");
    }
};
inline Run parallel(const std::vector<int>& cpus,const std::function<void(std::size_t)>& work){
    const auto count=cpus.size();if(!count)throw std::invalid_argument("No worker CPUs");
    Semaphore ready,start,done;std::atomic<bool> abort{false};
    std::vector<std::thread> threads;threads.reserve(count);
    std::vector<std::string> errors(count);Run result;result.worker_seconds.resize(count);result.actual_cpus.resize(count,-1);
    auto join=[&](){for(auto& t:threads)if(t.joinable())t.join();};
    try{
        for(std::size_t id=0;id<count;++id)threads.emplace_back([&,id](){
            try{pin(cpus[id]);}catch(const std::exception& e){errors[id]=e.what();}
            ready.post();start.wait();if(abort.load(std::memory_order_acquire))return;
            const auto begin=Clock::now();
            if(errors[id].empty())try{work(id);}catch(const std::exception& e){errors[id]=e.what();}catch(...){errors[id]="Unknown worker exception";}
            result.worker_seconds[id]=std::chrono::duration<double>(Clock::now()-begin).count();
            result.actual_cpus[id]=sched_getcpu();
            if(result.actual_cpus[id]!=cpus[id])errors[id]="Worker placement changed";
            done.post();
        });
    }catch(...){
        abort.store(true,std::memory_order_release);
        for(std::size_t id=0;id<threads.size();++id)start.post();
        join();throw;
    }
    for(std::size_t id=0;id<count;++id)ready.wait();
    rusage before{},after{};getrusage(RUSAGE_SELF,&before);
    const double cpu_start=cpu_seconds();const auto begin=Clock::now();
    for(std::size_t id=0;id<count;++id)start.post();
    for(std::size_t id=0;id<count;++id)done.wait();
    result.wall=std::chrono::duration<double>(Clock::now()-begin).count();result.cpu=cpu_seconds()-cpu_start;
    getrusage(RUSAGE_SELF,&after);
    join();for(const auto& error:errors)if(!error.empty())throw std::runtime_error(error);
    result.voluntary=after.ru_nvcsw-before.ru_nvcsw;result.involuntary=after.ru_nivcsw-before.ru_nivcsw;result.minor_faults=after.ru_minflt-before.ru_minflt;
    return result;
}
inline void require(bool good,const char* message){if(!good)throw std::runtime_error(message);}
template<class T>inline void json_array(const T& values){std::cout<<'[';bool first=true;for(auto v:values){if(!first)std::cout<<',';first=false;std::cout<<v;}std::cout<<']';}
inline std::uint64_t quantile(std::vector<std::uint64_t> v,double p){std::sort(v.begin(),v.end());return v[std::size_t(std::ceil(p*v.size()))-1];}
}
