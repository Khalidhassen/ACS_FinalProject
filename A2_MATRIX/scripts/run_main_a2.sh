#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/build_main_a2.sh
python3 scripts/selftest_a2.py
python3 scripts/selftest_roofline.py
python3 scripts/collect_main_a2.py "$@"
