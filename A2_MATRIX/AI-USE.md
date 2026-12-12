# AI-use disclosure

## My contribution

I carried out the experiments on my own ASUS-TUF laptop. I set up the WSL
workspace and compiler environment, organized the project folders, selected the
Performance power policy and kept the laptop plugged in. I compiled the code,
ran the supplied correctness checks, completed the pilot and main collections,
and supplied the terminal output and original result archives for review.

My main collection contains 1,285 matrix trials and 20 bandwidth/compute-probe
trials. My earlier pilot contains 88 trials. These are actual measurements from
my laptop, with recorded source hashes, compiler flags, power snapshots and
worker placement. The collection and hands-on execution are my contribution;
the assistant's software-check timings are excluded from my results.

## AI contribution

OpenAI Codex proposed most of the benchmark design and wrote most of the C++
kernels, input generation, correctness/collection/validation/analysis scripts,
plots and documentation drafts, including this note. AI also reviewed the
uploaded raw output, recomputed metrics, and drafted the interpretation from the
verified data. I do not claim independent authorship of the generated code,
Python reference oracle, validators or report prose.

The separate Python and C++ implementations provide cross-checks, but both were
AI-assisted. They should not be described as independently human-authored
validation. I am responsible for reading, understanding and reviewing the
submitted implementation, figures and conclusions.

## What was tested

On my laptop, I ran 336 supplied matrix-reference tests and 15 invalid-input
checks, then 18 reference-probe checks and four more invalid-input checks. The
reference matrix tests reconstruct the generator and CSR representation and
compute every small output separately. Each timing process also checks its
outputs; larger timed matrices use sampled double-reference checks plus an
all-output finite check, not exhaustive verification.

Fresh automated analysis checked all main trials, original archive/raw hashes,
source snapshots, exact design coverage, OpenMP placements, time/FLOP identities
and agreement among implementations. During preparation, the assistant also
checked that validators reject altered or missing raw results and examined the
scalar/SIMD disassembly. Those preparation checks support software reliability
and are kept distinct from my laptop's performance measurements.

## Assumptions corrected or limited

- Dense GEMM was not allowed to skip zero A entries. Otherwise the dense/sparse
  baseline would be misleading.
- CSR actual-operation FLOP/s was kept separate from dense-equivalent FLOP/s.
- Extra threads and wider/column layouts were tested rather than assumed to
  help. The main results retain cases where they lose.
- Conversion was included in a clearly labeled additive reuse model; the report
  does not call this a measured cold end-to-end timing.
- The smallest 1%-requested-density input has zero nonzeros. AI-assisted data
  review identified it; its timing is retained as an empty-A control, while its
  zero-work sparse FLOP/s and roofline points are omitted.
- The density cross-over is reported as a sampled interval, with overlapping
  timing ranges disclosed, rather than an invented exact threshold.
- WSL worker IDs are not claimed as verified physical-core/P/E/SMT placements.
  Actual host clocks and PMU/cache-miss rates are not invented.
- Useful-byte bandwidth and intensity use one convention. Cache-resident points
  are not judged against the streaming-memory line as a strict DRAM ceiling.

## Predictions and original evidence

AI-assisted hypotheses were saved before pilot collection and again before the
main study, after pilot review. The report states that sequence explicitly.
Both original uploaded ZIPs are preserved byte-for-byte; failed or misleading
cases are not silently rewritten. Pilot, main and assistant-environment runs
are never pooled. I have not claimed hand calculations, independent validator
implementation, or report revisions that the recorded work does not establish.
