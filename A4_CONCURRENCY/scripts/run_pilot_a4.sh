#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/build_a4.sh
python3 scripts/selftest_a4.py
python3 scripts/collect_a4.py --pilot "$@"
