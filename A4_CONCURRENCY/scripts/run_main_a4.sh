#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
printf '%s\n' 'A4 coordinator revision 3: POSIX semaphores'
bash scripts/build_main_a4.sh
python3 scripts/selftest_main_a4.py
python3 scripts/collect_main_a4.py "$@"
