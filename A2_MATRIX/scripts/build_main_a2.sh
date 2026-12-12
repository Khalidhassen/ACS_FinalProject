#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/build_a2.sh
CXX=${CXX:-g++}
flags=(-std=c++17 -O3 -mavx2 -fno-tree-loop-vectorize -fno-tree-slp-vectorize -ffp-contract=off -fopenmp -Wall -Wextra -Wpedantic)
"$CXX" "${flags[@]}" src/a2_roofline.cpp -o bin/a2_roofline
printf '%q ' "$CXX" "${flags[@]}" > bin/roofline_build_flags.txt
printf '\n' >> bin/roofline_build_flags.txt
objdump -d -M intel -C bin/a2_roofline > bin/roofline_assembly.txt
echo 'Built the matrix benchmark and roofline probes.'
