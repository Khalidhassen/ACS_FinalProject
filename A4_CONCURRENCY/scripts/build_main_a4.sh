#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/build_a4.sh
CXX=${CXX:-g++}
"$CXX" -std=c++17 -O3 -march=native -pthread -Wall -Wextra -Wpedantic src/a4_ext_unit.cpp -o bin/a4_ext_unit
"$CXX" -std=c++17 -O1 -g -pthread -fno-omit-frame-pointer -fno-pie -no-pie -fsanitize=address,undefined -Wall -Wextra -Wpedantic src/a4_ext_unit.cpp -o bin/a4_ext_unit_sanitized
if "$CXX" -std=c++17 -O1 -g -pthread -fno-omit-frame-pointer -fno-pie -no-pie -fsanitize=thread src/a4_ext_unit.cpp -o bin/a4_ext_unit_tsan > bin/ext_tsan_build.txt 2>&1; then
    printf 'PASS\n' > bin/ext_tsan_build_status.txt
else
    printf 'UNAVAILABLE\n' > bin/ext_tsan_build_status.txt
    rm -f bin/a4_ext_unit_tsan
fi
printf '%s\n' 'Extended unit flags mirror original release/ASan+UBSan/TSan flags; source src/a4_ext_unit.cpp.' > bin/ext_flags.txt
