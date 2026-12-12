#include "concurrent_table.hpp"
#include <array>
#include <cerrno>
#include <iostream>
#include <linux/perf_event.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <unistd.h>
#include "runtime.hpp"
int main(){try{
    const auto cpu=a4::allowed_cpus().front();a4::pin(cpu);
    const std::array<std::uint64_t,3> events={PERF_COUNT_HW_CPU_CYCLES,PERF_COUNT_HW_INSTRUCTIONS,PERF_COUNT_HW_CACHE_MISSES};
    std::array<int,3> fds{},errors{};std::array<std::array<std::uint64_t,3>,3> readings{};unsigned supported=0;
    for(unsigned i=0;i<3;++i){perf_event_attr attr{};attr.type=PERF_TYPE_HARDWARE;attr.size=sizeof(attr);attr.config=events[i];attr.disabled=1;attr.exclude_kernel=1;attr.exclude_hv=1;attr.read_format=PERF_FORMAT_TOTAL_TIME_ENABLED|PERF_FORMAT_TOTAL_TIME_RUNNING;
        fds[i]=int(syscall(__NR_perf_event_open,&attr,0,-1,-1,0));if(fds[i]<0)errors[i]=errno;else{ioctl(fds[i],PERF_EVENT_IOC_RESET,0);if(ioctl(fds[i],PERF_EVENT_IOC_ENABLE,0)<0)errors[i]=errno;}}
    std::uint64_t state=4320;for(unsigned i=0;i<2000000;++i)state=a4::mix(state+i);
    for(unsigned i=0;i<3;++i)if(fds[i]>=0){if(ioctl(fds[i],PERF_EVENT_IOC_DISABLE,0)<0)errors[i]=errno;
        if(read(fds[i],readings[i].data(),sizeof(readings[i]))!=ssize_t(sizeof(readings[i])))errors[i]=errno?errno:EIO;
        close(fds[i]);if(!errors[i]&&readings[i][1]&&readings[i][2])++supported;}
    std::cout<<"{\"status\":\""<<(supported?"PARTIAL_OR_AVAILABLE":"UNAVAILABLE")<<"\",\"cpu\":"<<cpu<<",\"probe_only\":true,\"checksum\":"<<state<<",\"event_names\":[\"cycles\",\"instructions\",\"generic_cache_misses\"],\"errno\":";a4::json_array(errors);
    std::cout<<",\"readings_count_time_enabled_time_running\":[";for(unsigned i=0;i<3;++i){if(i)std::cout<<',';a4::json_array(readings[i]);}std::cout<<"]}\n";
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
