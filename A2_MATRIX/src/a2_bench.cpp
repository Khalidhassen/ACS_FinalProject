#include "kernels.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numeric>
#include <omp.h>
#include <sched.h>
#include <stdexcept>
#include <string>
#include <vector>

static std::uint64_t next_random(std::uint64_t& state) {
    std::uint64_t z=(state+=0x9e3779b97f4a7c15ULL);
    z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;
    z=(z^(z>>27))*0x94d049bb133111ebULL;
    return z^(z>>31);
}
static float nonzero_value(std::uint64_t v) {
    const float magnitude=float(1+((v>>1)%16))/16.0f;
    return (v&1)?magnitude:-magnitude;
}
static std::uint64_t integer(const char *arg, std::uint64_t low, std::uint64_t high) {
    std::uint64_t v=0;
    std::string s(arg);
    const auto parsed=std::from_chars(s.data(),s.data()+s.size(),v);
    if (parsed.ec!=std::errc() || parsed.ptr!=s.data()+s.size() || v<low || v>high)
        throw std::runtime_error("Invalid integer argument: "+s);
    return v;
}
static double cpu_seconds() {
    timespec t{};
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t)) throw std::runtime_error("CPU timer failed");
    return double(t.tv_sec)+double(t.tv_nsec)*1e-9;
}
static std::vector<int> affinity() {
    cpu_set_t mask;
    CPU_ZERO(&mask);
    if (sched_getaffinity(0,sizeof(mask),&mask)) throw std::runtime_error("sched_getaffinity failed");
    std::vector<int> result;
    for (int i=0;i<CPU_SETSIZE;++i) if (CPU_ISSET(i,&mask)) result.push_back(i);
    return result;
}
template<class T> static void array_json(const std::vector<T>& x) {
    std::cout<<'[';
    for (std::size_t i=0;i<x.size();++i) { if (i) std::cout<<','; std::cout<<x[i]; }
    std::cout<<']';
}
static int run(int argc,char **argv) {
    if (argc!=15 && argc!=16)
        throw std::runtime_error("Usage: a2_bench M K N density dense|csr scalar|simd threads row|column tile kblock repetitions seed uniform|banded|imbalanced check_limit [--dump]");
    const int m=int(integer(argv[1],1,8192)), k=int(integer(argv[2],1,8192)), n=int(integer(argv[3],1,8192));
    std::size_t consumed=0;
    const double density=std::stod(argv[4],&consumed);
    if (consumed!=std::string(argv[4]).size() || !std::isfinite(density) || density<0 || density>1)
        throw std::runtime_error("Density must be finite in [0,1]");
    const std::string algorithm=argv[5], mode=argv[6], layout=argv[8], structure=argv[13];
    if ((algorithm!="dense" && algorithm!="csr") || (mode!="scalar" && mode!="simd") ||
        (layout!="row" && layout!="column") ||
        (structure!="uniform" && structure!="banded" && structure!="imbalanced"))
        throw std::runtime_error("Unknown algorithm, mode, layout or structure");
    const int threads=int(integer(argv[7],1,64)), tile=int(integer(argv[9],1,8192));
    const int kblock=int(integer(argv[10],1,8192));
    const std::uint64_t reps=integer(argv[11],1,1000000000ULL), seed=integer(argv[12],0,UINT64_MAX);
    const std::uint64_t check_limit=integer(argv[14],1,1000000000ULL);
    const bool dump=argc==16;
    if (dump && std::string(argv[15])!="--dump") throw std::runtime_error("Unknown extra argument");
    const std::size_t asize=std::size_t(m)*k, bsize=std::size_t(k)*n, csize=std::size_t(m)*n;
    const std::uint64_t resident_upper=12ULL*asize+4ULL*(bsize+csize)+8ULL*(m+1);
    if (resident_upper>1536ULL*1024*1024) throw std::runtime_error("Safety limit: allocation estimate exceeds 1.5 GiB");
    if (dump && asize+bsize+csize>100000) throw std::runtime_error("--dump is limited to small correctness cases");
    if (mode=="simd" && !__builtin_cpu_supports("avx2")) throw std::runtime_error("AVX2 required");
    omp_set_dynamic(0);
    std::vector<float> a(asize), b(bsize), c(csize,std::numeric_limits<float>::quiet_NaN());
    std::uint64_t state=seed;
    const int band_width=std::min(k,int(std::llround(density*k)));
    const int heavy_rows=(m+7)/8;
    const double heavy_fraction=double(heavy_rows)/m;
    const double heavy_p=std::min(1.0,density/heavy_fraction);
    const double light_p=heavy_fraction==1?0:std::max(0.0,(density-heavy_fraction)/(1-heavy_fraction));
    for (int i=0;i<m;++i) for (int p=0;p<k;++p) {
        const std::uint64_t u=next_random(state), value=next_random(state);
        bool present;
        if (structure=="banded") {
            const int start=int(std::uint64_t(i)*k/m);
            present=((p-start+k)%k)<band_width;
        } else {
            const double probability=structure=="uniform"?density:(i<heavy_rows?heavy_p:light_p);
            present=double(u>>11)*0x1.0p-53<probability;
        }
        a[std::size_t(i)*k+p]=present?nonzero_value(value):0.0f;
    }
    // Generate the same mathematical B for either memory layout. No packing is
    // included in the kernel timing, and no extra conversion speedup is claimed.
    for (int p=0;p<k;++p) for (int j=0;j<n;++j) {
        const float value=nonzero_value(next_random(state));
        b[layout=="row"?std::size_t(p)*n+j:std::size_t(j)*k+p]=value;
    }
    std::vector<std::size_t> row;
    std::vector<std::uint32_t> col;
    std::vector<float> val;
    const double conversion_start=omp_get_wtime();
    row.resize(m+1);
    const std::size_t nonzeros=std::count_if(a.begin(),a.end(),[](float v){return v!=0;});
    // Count, allocation, and fill are all charged to dense-to-CSR conversion.
    col.reserve(nonzeros); val.reserve(nonzeros);
    for (int i=0;i<m;++i) {
        row[i]=val.size();
        for (int p=0;p<k;++p) if (a[std::size_t(i)*k+p]!=0) {
            col.push_back(std::uint32_t(p)); val.push_back(a[std::size_t(i)*k+p]);
        }
    }
    row[m]=val.size();
    const double conversion_seconds=omp_get_wtime()-conversion_start;
    if (row.front()!=0 || row.back()!=nonzeros || col.size()!=val.size()) throw std::runtime_error("CSR shape invariant failed");
    std::size_t minrow=std::size_t(k), maxrow=0;
    for (int i=0;i<m;++i) {
        minrow=std::min(minrow,row[i+1]-row[i]); maxrow=std::max(maxrow,row[i+1]-row[i]);
        for (std::size_t p=row[i];p<row[i+1];++p)
            if (col[p]>=std::uint32_t(k) || val[p]==0 || (p>row[i] && col[p]<=col[p-1]))
                throw std::runtime_error("CSR sorted, unique, nonzero invariant failed");
    }
    const MatrixView view{m,k,n,tile,kblock,layout=="column",a.data(),b.data(),c.data(),row.data(),col.data(),val.data()};
    const auto kernel=algorithm=="dense"?(mode=="scalar"?dense_scalar:dense_simd):(mode=="scalar"?csr_scalar:csr_simd);
    std::vector<std::vector<int>> thread_masks(threads);
    std::vector<int> thread_cpus(threads,-1);
    int actual_threads=1;
    if (threads>1) {
#pragma omp parallel num_threads(threads)
        {
            const int tid=omp_get_thread_num();
            thread_masks[tid]=affinity(); thread_cpus[tid]=sched_getcpu();
#pragma omp single
            actual_threads=omp_get_num_threads();
        }
    } else { thread_masks[0]=affinity(); thread_cpus[0]=sched_getcpu(); }
    if (actual_threads!=threads) throw std::runtime_error("OpenMP created fewer workers than requested");
    auto pass=[&]() {
        if (threads==1) { for (int i=0;i<m;++i) kernel(view,i); }
        else {
#pragma omp parallel for schedule(static) num_threads(threads)
            for (int i=0;i<m;++i) kernel(view,i);
        }
    };
    pass(); pass();
    const double cpu_start=cpu_seconds(), start=omp_get_wtime();
    for (std::uint64_t r=0;r<reps;++r) pass();
    const double elapsed=omp_get_wtime()-start, cpu_elapsed=cpu_seconds()-cpu_start;
    // Small matrices: exhaustive double reference. Large matrices: deterministic
    // sampled cells plus a finite check over EVERY output. These checks are not timed.
    const bool full=std::uint64_t(m)*k*n<=check_limit;
    const std::size_t checks=full?csize:std::min(csize,std::size_t(2048));
    double max_error=0, max_scaled_error=0, checksum=0, sum_squares=0;
    for (std::size_t q=0;q<csize;++q) {
        if (!std::isfinite(c[q])) throw std::runtime_error("Non-finite output");
        checksum+=c[q]; sum_squares+=double(c[q])*c[q];
    }
    std::uint64_t sample_state=seed^0xa2a2a2a2ULL;
    for (std::size_t q=0;q<checks;++q) {
        const std::size_t cell=full?q:(q<2?(q?csize-1:0):next_random(sample_state)%csize);
        const int i=int(cell/n), j=int(cell%n);
        double ref=0, bound=0;
        for (int p=0;p<k;++p) {
            const double product=double(a[std::size_t(i)*k+p])*b[layout=="row"?std::size_t(p)*n+j:std::size_t(j)*k+p];
            ref+=product; bound+=std::abs(product);
        }
        const double got=c[layout=="row"?std::size_t(i)*n+j:std::size_t(j)*m+i];
        const double error=std::abs(got-ref), tolerance=2e-5+5e-5*bound;
        max_error=std::max(max_error,error); max_scaled_error=std::max(max_scaled_error,error/tolerance);
        if (error>tolerance) throw std::runtime_error("Reference check failed at "+std::to_string(i)+","+std::to_string(j));
    }
    const double flops=algorithm=="dense"?2.0*m*k*n:2.0*nonzeros*n;
    const std::uint64_t dense_bytes=4ULL*(asize+bsize+csize);
    const std::uint64_t sparse_bytes=8ULL*nonzeros+sizeof(std::size_t)*row.size()+4ULL*(bsize+csize);
    std::cout<<std::setprecision(17);
    std::cout<<"{\"m\":"<<m<<",\"k\":"<<k<<",\"n\":"<<n<<",\"requested_density\":"<<density
        <<",\"actual_density\":"<<double(nonzeros)/asize<<",\"nnz\":"<<nonzeros
        <<",\"algorithm\":\""<<algorithm<<"\",\"mode\":\""<<mode<<"\",\"threads\":"<<threads
        <<",\"actual_threads\":"<<actual_threads<<",\"layout\":\""<<layout<<"\",\"tile\":"<<tile<<",\"kblock\":"<<kblock
        <<",\"structure\":\""<<structure<<"\",\"seed\":"<<seed<<",\"repetitions\":"<<reps
        <<",\"wall_seconds\":"<<elapsed<<",\"cpu_seconds\":"<<cpu_elapsed<<",\"seconds_per_multiply\":"<<elapsed/reps
        <<",\"algorithm_flops_per_multiply\":"<<flops<<",\"gflops\":"<<flops*reps/elapsed/1e9
        <<",\"dense_equivalent_gflops\":"<<2.0*m*k*n*reps/elapsed/1e9
        <<",\"conversion_seconds\":"<<conversion_seconds<<",\"dense_working_set_bytes\":"<<dense_bytes
        <<",\"csr_working_set_bytes\":"<<sparse_bytes<<",\"logical_resident_bytes\":"<<dense_bytes+8ULL*nonzeros+sizeof(std::size_t)*row.size()
        <<",\"min_nnz_per_row\":"<<minrow<<",\"max_nnz_per_row\":"<<maxrow
        <<",\"reference_check\":\""<<(full?"exhaustive":"sampled")<<"\",\"checked_cells\":"<<checks
        <<",\"max_abs_error\":"<<max_error<<",\"max_scaled_error\":"<<max_scaled_error
        <<",\"checksum\":"<<checksum<<",\"sum_squares\":"<<sum_squares<<",\"thread_cpus\":";
    array_json(thread_cpus); std::cout<<",\"thread_affinities\":[";
    for (int t=0;t<threads;++t) { if (t) std::cout<<','; array_json(thread_masks[t]); }
    std::cout<<"],\"correctness\":\"PASS\"";
    if (dump) {
        std::cout<<",\"a\":"; array_json(a); std::cout<<",\"b\":"; array_json(b);
        std::cout<<",\"c\":"; array_json(c); std::cout<<",\"csr_row\":"; array_json(row);
        std::cout<<",\"csr_col\":"; array_json(col); std::cout<<",\"csr_val\":"; array_json(val);
    }
    std::cout<<"}\n";
    return 0;
}
int main(int argc,char **argv) {
    try { return run(argc,argv); }
    catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
