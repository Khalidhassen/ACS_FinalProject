#include "kernels.hpp"
#include <algorithm>
#if A2_SIMD
#include <immintrin.h>
#define DENSE_NAME dense_simd
#define CSR_NAME csr_simd
static float horizontal_sum(__m256 x) {
    alignas(32) float lane[8];
    _mm256_store_ps(lane, x);
    float result=0;
    for (float v: lane) result+=v;
    return result;
}
#else
#define DENSE_NAME dense_scalar
#define CSR_NAME csr_scalar
#endif

void DENSE_NAME(const MatrixView& v, int i) {
    const float *ar=v.a+std::size_t(i)*v.k;
    if (v.column_major) {
        // Column-major B permits contiguous k loads, but requires a reduction.
        for (int j=0;j<v.n;++j) {
            const float *bc=v.b+std::size_t(j)*v.k;
            float sum=0;
            int p=0;
#if A2_SIMD
            __m256 acc=_mm256_setzero_ps();
            for (;p+8<=v.k;p+=8)
                acc=_mm256_add_ps(acc,_mm256_mul_ps(_mm256_loadu_ps(ar+p),_mm256_loadu_ps(bc+p)));
            sum=horizontal_sum(acc);
#endif
            for (;p<v.k;++p) sum+=ar[p]*bc[p];
            v.c[std::size_t(j)*v.m+i]=sum;
        }
        return;
    }
    float *cr=v.c+std::size_t(i)*v.n;
    std::fill(cr,cr+v.n,0.0f);
    for (int kb=0;kb<v.k;kb+=v.kblock) {
        const int kend=std::min(v.k,kb+v.kblock);
        for (int jb=0;jb<v.n;jb+=v.tile) {
            const int end=std::min(v.n,jb+v.tile);
            for (int p=kb;p<kend;++p) {
                // Dense GEMM intentionally visits every k, including zero A.
                const float a=ar[p];
                const float *br=v.b+std::size_t(p)*v.n;
                int j=jb;
#if A2_SIMD
                const __m256 av=_mm256_set1_ps(a);
                for (;j+8<=end;j+=8)
                    _mm256_storeu_ps(cr+j,_mm256_add_ps(_mm256_loadu_ps(cr+j),_mm256_mul_ps(av,_mm256_loadu_ps(br+j))));
#endif
                for (;j<end;++j) cr[j]+=a*br[j];
            }
        }
    }
}

void CSR_NAME(const MatrixView& v, int i) {
    const std::size_t begin=v.row[i], finish=v.row[i+1];
    if (v.column_major) {
        for (int j=0;j<v.n;++j) {
            const float *bc=v.b+std::size_t(j)*v.k;
            float sum=0;
            std::size_t p=begin;
#if A2_SIMD
            __m256 acc=_mm256_setzero_ps();
            for (;p+8<=finish;p+=8) {
                const __m256i indices=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(v.col+p));
                const __m256 bv=_mm256_i32gather_ps(bc,indices,4);
                acc=_mm256_add_ps(acc,_mm256_mul_ps(_mm256_loadu_ps(v.val+p),bv));
            }
            sum=horizontal_sum(acc);
#endif
            for (;p<finish;++p) sum+=v.val[p]*bc[v.col[p]];
            v.c[std::size_t(j)*v.m+i]=sum;
        }
        return;
    }
    float *cr=v.c+std::size_t(i)*v.n;
    std::fill(cr,cr+v.n,0.0f);
    for (int jb=0;jb<v.n;jb+=v.tile) {
        const int end=std::min(v.n,jb+v.tile);
        for (std::size_t p=begin;p<finish;++p) {
            const float a=v.val[p];
            const float *br=v.b+std::size_t(v.col[p])*v.n;
            int j=jb;
#if A2_SIMD
            const __m256 av=_mm256_set1_ps(a);
            for (;j+8<=end;j+=8)
                _mm256_storeu_ps(cr+j,_mm256_add_ps(_mm256_loadu_ps(cr+j),_mm256_mul_ps(av,_mm256_loadu_ps(br+j))));
#endif
            for (;j<end;++j) cr[j]+=a*br[j];
        }
    }
}
