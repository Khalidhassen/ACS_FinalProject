# Roofline model and limits

## One byte convention

The streaming-add probe reports useful bandwidth in decimal GB/s: two float32
input reads plus one output write, or 12 bytes per element. The intensity model
uses useful logical data bytes consistently:

- Dense work: F = 2 M K N; D = 4 (M K + K N + M N).
- CSR work: F = 2 nnz N; D = 8 nnz + 8 (M + 1) + 4 (K N + M N).
- Model intensity: I = F / D FLOPs per useful byte.
- Optimistic memory reference: P = bandwidth_GB_s × I GFLOP/s.

The CSR expression includes four-byte indices, four-byte values and eight-byte
row offsets on this 64-bit platform. The retained dense copy of A is excluded
from CSR kernel working bytes because the timed CSR kernel does not read it;
combined resident storage is recorded separately.

These expressions assume each logical input/representation is fetched once
and the result written once. They are not a measurement of actual DRAM traffic.
Tiles can reread indices/B/C; ordinary stores can cause write allocation; input
reuse across repetitions can keep small cases in cache. Consequently this
single-pass useful-byte memory reference is **not a strict DRAM ceiling for
cached small cases**. Cache-resident points can exceed it without violating
roofline reasoning. Discuss large working sets separately and do not infer
memory-controller utilization or cache-miss rates from this model.

## Compute reference and estimated peak

The register probe measures throughput for independent multiply/add AVX2
operations under the same guest worker binding. This supplies an empirical
compute reference without assuming that a WSL CPU number identifies a P-core.
The matrix kernels use separate multiply/add too, but have memory, indexing,
loop and reduction costs absent from the probe.

For an explicitly optimistic **single P-core FMA hardware estimate**:

    2 vector FMAs/cycle × 8 float32 lanes × 2 FLOPs/FMA × 4.7 GHz
    = 150.4 GFLOP/s

Intel documents a 4.7 GHz maximum P-core turbo for this i7-12700H and describes
the up-to-two 256-bit FMA units/32 float32 FLOPs-per-cycle AVX2 configuration.
The estimate assumes that configuration and maximum turbo together. The main
matrix kernels disable FMA contraction, so this is a hardware context line,
not their practical non-FMA ceiling. A measured guest worker can run on an
E-core, share a physical core, or operate below turbo. Do not claim that 4.7 GHz
was measured. Do not multiply this P-core estimate by fourteen and describe
that as this hybrid laptop's aggregate peak.

Use one-worker bandwidth and compute references for one-worker matrix points.
For the fourteen-worker size results, use the matched aggregate empirical
probes and disclose the guest placement limitation. Plot algorithm FLOP/s,
never CSR dense-equivalent FLOP/s, on a roofline.

Sources:

- [Intel i7-12700H specifications](https://www.intel.com/content/www/us/en/products/sku/132228/intel-core-i712700h-processor-24m-cache-up-to-4-70-ghz/specifications.html)
- [Intel AVX overview, AVX2 throughput note 3](https://www.intel.com/content/www/us/en/products/details/processors/xeon/features/advanced-vector-extensions-512.html)

## Conversion amortization

For the same shape, actual density, layout, mode and worker count, let td be
median warm dense time, ts median warm CSR time, and tc median dense-to-CSR
conversion time from the CSR trials. If ts < td, the modeled strict win occurs
for integer reuse count R > tc / (td - ts). The smallest R is
floor(tc / (td - ts)) + 1. If ts >= td, no positive reuse count amortizes the
conversion under that measured kernel comparison.

This is an additive model using measured conversion and warm kernel times.
It is not a direct measurement of a cold one-off end-to-end call. Allocation,
conversion cache effects and unrelated input-layout packing can affect a real
application. Keep this limitation beside any one-off recommendation.
