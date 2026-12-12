# Starter software checks

The assistant ran these checks while preparing this starter:

- Clean GCC build with warnings enabled.
- 336 small-matrix tests against a separate Python generator, CSR reconstruction,
  and exact reference multiplication, plus 15 invalid-input rejection tests.
- Complete 44-condition, 88-trial pilot and audit of saved results, arithmetic,
  source hashes, worker bindings, and raw file hashes.
- A deliberately byte-modified raw JSON file was rejected by the auditor, even
  though its parsed numerical values were unchanged.
- Disassembly showed no packed multiply/add/gather instructions in the scalar
  kernel object and packed AVX2 operations in the SIMD object.

These are software checks in the assistant's environment. Its benchmark data and
binaries are excluded from this download. Build and run the supplied tests and
pilot on my ASUS laptop to obtain my own original results. At that starter stage, main collection and reporting remained to be completed.
The final package now includes my completed laptop main study and report.

## Additional checks before main-study delivery

- Rebuilt the unchanged matrix kernels and new roofline probe executable.
- Repeated all 336 matrix reference checks and 15 invalid-input checks.
- Passed 18 independent Python float32/array-reference checks for the probes,
  plus four probe invalid-input checks.
- Passed the main collector's small smoke study: 28 matrix trials and eight
  probe trials, followed by the complete audit.
- The main auditor rejected byte-modified JSON and missing trial coverage.
- Verified all 257 main conditions are unique and include the planned density,
  worker-count and size ranges.
- Checked 2,048-square dense/CSR outputs and a rectangular column-layout CSR
  case, with up to nine guest workers available in the preparation environment.
- Disassembly confirmed eight AVX2 multiply/add pairs in the compute probe's
  loop and no FMA instructions in the probe executable.

These remain assistant-environment software checks. The original uploaded
laptop pilot is included separately, with its provenance, and is never pooled
with assistant-machine timings. Those checks preceded the full main experiment. The final main ZIP now records
my laptop collection separately; read `REPORT.md` for its validated results.
