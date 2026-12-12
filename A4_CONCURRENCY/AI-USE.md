# AI-use disclosure — A4

## My contribution

I carried out the project on my own ASUS laptop. I set up the Windows/WSL environment, extracted and installed the supplied project files, compiled and launched the checks and experiments, and supplied the original result archives. I reran the workflow after the race-tool blockers, captured the error messages, and shared the new outputs. Those hands-on runs produced the laptop measurements in this submission.

I also directed the workflow through my questions and requests, including the project scope, next steps, timing and submission requirements. My diagnostic capture and reruns made it possible to distinguish a failed pre-main launch from a completed study. I am responsible for reviewing the submitted files and understanding the conclusions I present. I do not claim undocumented manual calculations, independent authorship of the validation code, or that I wrote all the report prose myself.

## AI assistance

OpenAI Codex wrote most of the C++ table/benchmark and stress-test code, Python collection/reference/history/validation scripts, analysis and plotting code, and the documentation and report drafts. It proposed controls, pre-collection predictions and interpretations, diagnosed the supplied errors, and produced the coordinator revisions. The Python and C++ checks are separate implementations but both were AI-written; they are not independent human-authored verification.

For the final archive, Codex reran the byte/source/coverage audit on my uploaded main results, checked the actual race-tool logs, calculated the summaries and paired ratios, generated the figures, and prepared the report and repository files. The package audit concerns recorded data. No performance result measured on the preparation machine is substituted for my laptop's data.

## Checks, changes and rejected claims

- The first main launch stopped before collection when Helgrind flagged notifications outside the associated mutex. A second revision moved notifications under that mutex. An extended check then reported warnings inside the condition-variable wait path. I supplied both outputs and reran the corrected workflow.
- Revision 3 replaced the ready/start/done coordinator with POSIX semaphores. No application warning suppressions or error overrides were added. The original pilot source, revision-2 coordinator and failed outputs are retained. The table operations and workload definitions were preserved; pilot and main timings are not pooled.
- In my completed main session, TSan compiled but could not initialize. Both standard and 16-worker extended suites instead passed Helgrind with zero reported errors and its default suppressions. The report does not call the main TSan run a pass. Leak checking was explicitly disabled.
- Validation checked all 825 trials, 1,045 raw-file hashes, exact design coverage, source snapshots, placement, rate/count identities and latency quantiles. It also checked 126 Python sequential/trace oracle cases and 52 bounded histories. Full independent Python trace reconstruction covered 135 trace groups; the other large traces use paired fingerprints and the frozen source rather than a claim of exhaustive independent reconstruction.
- The interpretation retains small-workload slowdowns and the one-worker padding control. Hot-key timing is not treated as a pure lock-contention experiment. Unavailable PMU events are not replaced with zeros, CPU-frequency estimates or inferred HITM counts.
- Process CPU/wall ratios for short batches were retained as diagnostics, not described as physical utilization. Separately measured empty-gate times were not subtracted from batch times or described as exact additive overhead fractions.

## What the evidence supports

The measurements are actual runs from my laptop, backed by the original raw archives. Automated tests, bounded history searches and race detectors provide substantial evidence for the tested implementation and schedules; they do not prove correctness for every possible execution. The report's claims and limitations follow that scope.
