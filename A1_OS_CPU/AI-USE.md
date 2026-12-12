# AI-use disclosure

I used OpenAI ChatGPT/Codex to help design and implement this project. AI generated the C++ benchmark, Python collector and wrapper, build and correctness scripts, combined validator, figures, and report/documentation drafts. These are not independently student-authored validators or an equal division of work.

I ran the environment checks and quota capability test on my ASUS-TUF laptop, downloaded and built the benchmark, executed its checks, ran the pilot and full repeated study, and supplied the original ZIP results. The performance numbers come from those laptop runs, not from the assistant's environment.

Codex compiled the C++ source and ran six small cases whose checksums were independently recomputed by a naive Python recurrence, plus five invalid-input cases. Those assistant-environment timings were not collected as performance-study data. The uploaded study was then checked for all 90 expected trials, actual affinity/quota settings, parent caps, fixed work, checksums, source hashes, derived throughput/CPU-time ratios, and power snapshots.

The AI-resilience checkpoint is a plausible flawed design: treating a quota as a per-thread percentage and increasing total work when adding threads. The implemented experiment uses a shared aggregate budget, a fixed total iteration count, and actual cgroup settings/counters. This is a corrected design pitfall, not a fabricated story about a bad benchmark that was run.

The one-worker negative control tests another faulty assumption: giving a process four allowed CPUs does not create four independent workers. WSL guest topology is also not promoted to verified physical SMT placement. Window-boundary overshoot and wider cgroup-statistic windows are disclosed rather than hidden or labeled hardware failures.

Predictions saved in the session ZIPs are AI-assisted and timestamped before their respective collections. The main-study predictions follow a successful pilot and should not be described as predictions made before all A1 measurements. I remain responsible for reviewing and explaining the submission.
