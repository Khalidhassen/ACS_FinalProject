# A1 rubric coverage

Weights are the assignment's 100 possible points, not points awarded.

| Category | Weight | Evidence and limits |
|---|---:|---|
| Technical depth | 25 | Affinity widths 1/2/4, aggregate quotas 50/100/200%/unlimited, four-worker factorial interaction; single-worker negative control. One integer-compute workload on guest CPUs, not a general workload survey. |
| Experimental rigor | 25 | Five repeats for each of 18 conditions, fixed work, reproducibly shuffled order, source snapshots/hashes, actual settings, parent-limit capture, correctness checks, environment and bracketed power records. No fixed CPU clock or host-wide isolation. |
| Analysis and insight | 30 | Quantitative interaction, effective CPU-time use, throttling/context switches, negative case, finite quota-period and virtualization limits. No measured physical-core/SMT mapping, PMU cycles, energy, or hardware frequency. |
| AI-use/reproducibility | 10 | Dedicated disclosure, before-collection predictions, raw ZIPs, parsed data, build/run/analysis scripts, and corrected quota/work-size pitfall. Main hypotheses were recorded after the earlier pilot. |
| Clarity and presentation | 10 | Report, three PNG/SVG figures, units, trial-range bars, summary tables and limitations. |

A passing automated validation status confirms its documented checks, not an instructor grade or proof that WSL host scheduling is controlled.
