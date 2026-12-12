#pragma once
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <atomic>
#include <chrono>
#include <condition_variable>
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
// Thread construction, pinning and ready wait are outside the batch timer.
// Timer includes wakeup, work and completion notification. Joins are outside it.
// Failed setup/work still reports completion; all created threads are joined.
// Revision 2: notify under the predicate mutex for strict Helgrind compatibility.
inline Run parallel(const std::vector<int>& cpus,const std::function<void(std::size_t)>& work){
    const auto count=cpus.size();if(!count)throw std::invalid_argument("No worker CPUs");
    std::mutex gate;std::condition_variable cv;std::size_t ready=0,done=0;bool go=false,abort=false;
    std::vector<std::thread> threads;threads.reserve(count);
    std::vector<std::string> errors(count);Run result;result.worker_seconds.resize(count);result.actual_cpus.resize(count,-1);
    auto join=[&](){for(auto& t:threads)if(t.joinable())t.join();};
    try{
        for(std::size_t id=0;id<count;++id)threads.emplace_back([&,id](){
            try{pin(cpus[id]);}catch(const std::exception& e){errors[id]=e.what();}
            {std::unique_lock<std::mutex> lock(gate);++ready;cv.notify_all();cv.wait(lock,[&](){return go||abort;});if(abort)return;}
            const auto start=Clock::now();
            if(errors[id].empty())try{work(id);}catch(const std::exception& e){errors[id]=e.what();}catch(...){errors[id]="Unknown worker exception";}
            result.worker_seconds[id]=std::chrono::duration<double>(Clock::now()-start).count();
            result.actual_cpus[id]=sched_getcpu();
            if(result.actual_cpus[id]!=cpus[id])errors[id]="Worker placement changed";
            {std::lock_guard<std::mutex> lock(gate);++done;cv.notify_all();}
        });
    }catch(...){
        {std::lock_guard<std::mutex> lock(gate);abort=true;cv.notify_all();}join();throw;
    }
    rusage before{},after{};
    {std::unique_lock<std::mutex> lock(gate);cv.wait(lock,[&](){return ready==count;});
        getrusage(RUSAGE_SELF,&before);const double cpu_start=cpu_seconds();const auto start=Clock::now();
        go=true;cv.notify_all();cv.wait(lock,[&](){return done==count;});
        result.wall=std::chrono::duration<double>(Clock::now()-start).count();result.cpu=cpu_seconds()-cpu_start;
        getrusage(RUSAGE_SELF,&after);
    }
    join();for(const auto& error:errors)if(!error.empty())throw std::runtime_error(error);
    result.voluntary=after.ru_nvcsw-before.ru_nvcsw;result.involuntary=after.ru_nivcsw-before.ru_nivcsw;result.minor_faults=after.ru_minflt-before.ru_minflt;
    return result;
}
inline void require(bool good,const char* message){if(!good)throw std::runtime_error(message);}
template<class T>inline void json_array(const T& values){std::cout<<'[';bool first=true;for(auto v:values){if(!first)std::cout<<',';first=false;std::cout<<v;}std::cout<<']';}
inline std::uint64_t quantile(std::vector<std::uint64_t> v,double p){std::sort(v.begin(),v.end());return v[std::size_t(std::ceil(p*v.size()))-1];}
}
