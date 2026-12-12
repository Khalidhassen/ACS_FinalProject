#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p bin
CXX=${CXX:-g++}
# Disable automatic vectorization in BOTH versions; only explicit AVX2 intrinsics
# implement the SIMD path. Disable FMA contraction in both for a fair comparison.
flags=(-std=c++17 -O3 -mavx2 -fno-tree-loop-vectorize -fno-tree-slp-vectorize -ffp-contract=off -fopenmp -Wall -Wextra -Wpedantic)
"$CXX" --version > bin/compiler.txt
printf '%q ' "$CXX" "${flags[@]}" > bin/build_flags.txt
printf '\n' >> bin/build_flags.txt
"$CXX" "${flags[@]}" -DA2_SIMD=0 -c src/kernels.cpp -o bin/kernels_scalar.o
"$CXX" "${flags[@]}" -DA2_SIMD=1 -c src/kernels.cpp -o bin/kernels_simd.o
"$CXX" "${flags[@]}" src/a2_bench.cpp bin/kernels_scalar.o bin/kernels_simd.o -o bin/a2_bench
objdump -d -M intel -C bin/kernels_scalar.o > bin/scalar_assembly.txt
objdump -d -M intel -C bin/kernels_simd.o > bin/simd_assembly.txt
echo 'Built bin/a2_bench; scalar and AVX2 assembly saved in bin/.'
