#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p bin
CXX=${CXX:-g++}
flags=(-std=c++17 -O3 -march=native -Wall -Wextra -Wpedantic)
"$CXX" --version > bin/compiler.txt
printf '%q ' "$CXX" "${flags[@]}" > bin/build_flags.txt
printf '\n' >> bin/build_flags.txt
"$CXX" "${flags[@]}" src/a3_bench.cpp -o bin/a3_bench
"$CXX" "${flags[@]}" src/a3_unit.cpp -o bin/a3_unit
"$CXX" -std=c++17 -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined \
    -Wall -Wextra -Wpedantic src/a3_unit.cpp -o bin/a3_unit_sanitized
printf '%s\n' 'g++ -std=c++17 -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Wpedantic src/a3_unit.cpp' > bin/sanitizer_flags.txt
echo 'Built benchmark, native unit checks, and AddressSanitizer/UndefinedBehaviorSanitizer checks.'
