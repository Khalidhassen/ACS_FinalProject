# Review of my first A2 laptop pilot

Source: `data/raw/a2-pilot-20261206-171902-489202.zip`. Both recorded Windows
power snapshots show Performance mode. The WSL guest exposed CPUs 0–19; the
pilot bound singleton places to guest CPUs 0–3 as requested. The recorded
cgroup and its root had no finite CPU quota.

The audit passed all 88 trials (44 conditions, two repeats), the 336 supplied
independent-reference tests and 15 invalid-input checks, raw byte hashes,
source snapshots, arithmetic identities and output agreement. Large timed
cases used sampled double-reference checks plus an all-output finite check;
they are not described as exhaustively checked.

The table reports medians of the two pilot repeats. These observations inform
the larger study; they are not final five-repeat results or statistical claims.

| Comparison | First time | Second time | Pilot observation |
|---|---:|---:|---|
| 256-square, 100% dense A, one worker: dense SIMD vs CSR SIMD | 1.409 ms | 1.620 ms | CSR was about 15% slower |
| A=512×256, B=256×96, 1% density, CSR SIMD: one vs four workers | 0.0152 ms | 0.0712 ms | Four workers took about 4.68× as long |
| 256-square, 10% density, CSR SIMD: row vs column layout | 0.1595 ms | 0.6709 ms | Column layout took about 4.21× as long |
| A=512×256, B=256×96, 10% density, four-worker CSR SIMD: uniform vs imbalanced rows | 0.1042 ms | 0.1771 ms | The imbalanced case took about 1.70× as long |

These results suggest that sparse indexing, gather/reduction costs, static row
imbalance and parallel-region overhead can erase an optimization's benefit.
They do not by themselves measure the fraction of time in each cause or prove
a particular cache miss rate. The completed main collection varied density, size, tile,
layout, structure and worker count with five repeats to test those explanations.
The resulting findings are in `REPORT.md`.

The dense baseline is my simple row-owned implementation, not optimized BLAS.
Any reported cross-over must remain specific to the tested implementations and
conditions. No pilot timing is pooled with the main experiment or the
assistant's software-check environment.
