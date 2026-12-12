#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p bin
CXX=${CXX:-g++}
flags=(-std=c++17 -O3 -march=native -pthread -Wall -Wextra -Wpedantic)
"$CXX" --version > bin/compiler.txt
printf '%q ' "$CXX" "${flags[@]}" > bin/build_flags.txt
printf '\n' >> bin/build_flags.txt
for name in a4_bench a4_unit pmu_probe; do
    "$CXX" "${flags[@]}" "src/$name.cpp" -o "bin/$name"
done
"$CXX" -std=c++17 -O1 -g -pthread -fno-omit-frame-pointer -fno-pie -no-pie \
    -fsanitize=address,undefined -Wall -Wextra -Wpedantic src/a4_unit.cpp -o bin/a4_unit_sanitized
printf '%s\n' '-std=c++17 -O1 -g -pthread -fno-omit-frame-pointer -fno-pie -no-pie -fsanitize=address,undefined' > bin/sanitizer_flags.txt
# Compilation and runtime support are different. Preserve both outcomes.
if "$CXX" -std=c++17 -O1 -g -pthread -fno-omit-frame-pointer -fno-pie -no-pie \
    -fsanitize=thread src/a4_unit.cpp -o bin/a4_unit_tsan > bin/tsan_build.txt 2>&1; then
    printf 'PASS\n' > bin/tsan_build_status.txt
else
    printf 'UNAVAILABLE\n' > bin/tsan_build_status.txt
    rm -f bin/a4_unit_tsan
fi
printf '%s\n' '-std=c++17 -O1 -g -pthread -fno-omit-frame-pointer -fno-pie -no-pie -fsanitize=thread' > bin/tsan_flags.txt
echo 'Built A4 benchmark, unit checks, ASan/UBSan, PMU probe; recorded TSan build outcome.'
