#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/build_a3.sh
python3 scripts/selftest_main_a3.py
python3 scripts/collect_main_a3.py "$@"
