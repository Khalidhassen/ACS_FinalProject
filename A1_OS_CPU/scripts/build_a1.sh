#!/usr/bin/env bash
set -euo pipefail
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p "$project/bin"
g++ -O3 -std=c++17 -pthread -Wall -Wextra -Wpedantic \
    "$project/src/a1_bench.cpp" -o "$project/bin/a1_bench"
echo "Built: $project/bin/a1_bench"
