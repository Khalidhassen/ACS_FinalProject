# AI-use disclosure — A3

## Approach and my contribution

I carried out the project on my own ASUS laptop. I set up and used the WSL
workspace, compiled the supplied code, launched the correctness checks and
benchmark collections, and provided the original pilot and main archives for
review. My execution produced the **66 pilot trials and 670 main trials** used
in the report. The recorded runs used the Performance power policy and verified
guest CPU placement. Those hands-on setup, execution and data-collection tasks
were my contribution; they were essential to obtaining the actual results.

OpenAI Codex proposed the experiments and wrote the C++ implementations, test
suites, collection/validation scripts, analysis/plotting script, and documentation
and report drafts. I do not claim that I independently authored those tests,
validators, calculations or interpretation. First-person report wording identifies
my project and experiments; it does not conceal the AI assistance documented here.

## Tool and scope

| Tool | Assistance |
|---|---|
| OpenAI Codex, December 7, 2026 | Blocked Bloom/XOR/Cuckoo implementation, packed fingerprints, benchmark driver, native and Python cross-checks, sanitizer workflow, pilot/main design, raw archive provenance, validation, derived tables, eight plots and report/documentation drafts |

The Python table interpreters and native implementation are separate
cross-checks, but both were AI-written. They are not claimed as independently
human-authored validation. My laptop executed the automated checks and timing
processes; the assistant reran the archive audits and analysis on the uploaded
bytes. Assistant-machine software checks are labeled separately and are excluded
from the performance results.

## What the workflow checked and corrected

- **Sizing versus achieved accuracy:** the original Bloom rule missed the 0.1%
  goal in the pilot. The unchanged constructor received a tighter sizing input
  for the main goal profile. Original/intermediate allocations were retained as
  diagnostics; measured FPR, constructor input and goal remain separate fields.
- **Honest failure reporting:** Cuckoo initial/pressure rejections, achieved loads,
  failed paths and attempted/successful operation rates remain in the results.
  Accepted-set correctness is not presented as complete insertion success.
- **Deletion and rollback:** exact live-key authorization, collision multiplicity,
  failed-insertion payload restoration and surviving-member checks protect against
  false negatives. Native and address/undefined-behavior checks passed; leak
  checking was disabled explicitly and is not claimed.
- **Accuracy provenance:** a bijective even/odd-preimage generator guarantees
  distinct inserted/nonmember domains. FPR uses a separate negative set; zero
  observations would retain a positive uncertainty bound. Six XOR goal-miss timing
  rows represent two distinct populations, not six independent populations.
- **Timing limitations:** raw latency samples and clock/wrapper samples remain
  available. Percentiles are not subtracted. Warm repeated-query throughput,
  short update batches and WSL placement limits are described explicitly.
- **Byte integrity:** original pilot/main ZIPs and manifests are preserved.
  Fresh analysis revalidated 837 main raw files and 125 pilot raw files before
  deriving the report tables. `.gitattributes` prevents raw-path normalization.

These checks and corrections were AI-assisted and automated. The disclosure
does not attribute independent human debugging or hand calculations to me when
those actions were not documented. Unsupported counters and unverified physical
core/frequency behavior are identified as limits rather than estimated results.
