#pragma once
#include <cstddef>
#include <cstdint>

struct MatrixView {
    int m, k, n, tile, kblock;
    bool column_major;
    const float *a, *b;
    float *c;
    const std::size_t *row;
    const std::uint32_t *col;
    const float *val;
};
// Each call owns one entire output row. Different workers never share elements.
void dense_scalar(const MatrixView&, int);
void dense_simd(const MatrixView&, int);
void csr_scalar(const MatrixView&, int);
void csr_simd(const MatrixView&, int);
