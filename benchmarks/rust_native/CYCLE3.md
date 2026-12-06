# RUST-001 cycle 3 — adaptive numeric selection (shadow only)

Scope: isolated experimental files; no production integration. User approved cycle and communication; P0 cognitive vertical remains independent of Rust. No native toolchain in this environment. No CI changes; coordinator authorization still requested.

## Contract
Profiles are offline measured medians keyed by rows, dimension, eligible count and number of contiguous spans. Candidate selection considers the approximate copied payload budget and estimated extra latency; defaults to reference for unknown profiles, insufficient margin or insufficient estimated budget. Experimental margin: at least 15% and 0.05 ms over dense. No hard deadlines, total RAM limits, CPU reservation, cache persistence, background calibration or native availability claims. Exact signature is deliberately conservative; same signature may still have different performance. Caller must keep input stable throughout search, including aliases and concurrent writers. In shadow, always return original dense candidate IDs and scores, with a receipt of the alternative agreement. Unexpected alternative errors propagate; future integration needs failure isolation, cancellation and owner lock. No route authority, sampling, identity or knowledge changes.

## Reproduction
Linux x86_64 Python 3.13.5 NumPy 2.3.5; OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1. From benchmarks/rust_native:
python -m pytest -q test_adaptive_probe.py
python bench_adaptive.py

Actual result 10 passed in 0.08 s (new suite only). Checks budget, unknown signature, marginal gain, both shadow alternatives, deliberate injected mismatch (test of reference preservation, not production defect), mutation between calls, empty/noncontiguous, threshold and nonfinite input, validation and calibration. No new concurrent writer test, Windows, native build or full Kernel regression.

Train matrix seed 42, test matrix seed 91, both 1000x10000. Calibration 20 timings per method per shape, including snapshot construction and alternative metadata. Holdout uses shifted masks with the same count/span signature, 20 queries per budget/case. 120 reference outputs matched exactly; 80 alternative comparisons agreed within tolerance, 40 dense-only, not counted as alternative matches. These are synthetic inputs and not independent QA. Median ms (component medians do not necessarily sum), p95 total:
| Layout / copy budget MB | selected | reference | selection | alternative | shadow total / p95 |
|---|---|---:|---:|---:|---:|
|50 clustered / 0|spans|2.808|0.066|0.187|3.172 / 3.528|
|50 clustered / 80|spans|2.700|0.066|0.177|3.089 / 3.491|
|200 dispersed / 0|spans|2.842|0.084|2.264|5.390 / 7.844|
|200 dispersed / 80|compact|2.961|0.099|1.803|5.050 / 5.335|
|800 clustered / 0|dense|2.754|0.070|0|2.848 / 3.710|
|800 clustered / 80|dense|2.853|0.071|0|2.945 / 3.306|

Calibration dense/spans/compact median: 3.105/0.176/0.455 (50); 3.263/2.290/1.815 (200); 3.399/2.897/12.261 (800). No speedup claimed for shadow itself, it executes reference plus optional extra work. No new RSS/CPU measurement; copy budget is estimated payload only. No production trace, no generalization beyond tested signatures, and no native performance. Test file blob b4d73674f6e035ff3e3915a5b0c4e8f06a1b61ff; module blob 9779f98715cf176f33bc391db1e1ecd09129c7f4; benchmark blob cbda343a7bdb51ae8151dd9bc22e88f7fb812d65.

## Integration requests
P63: keep reference path and P0 independent; do not install/activate this module. Memory: propose aggregate counters for candidate count/runs and mutations without raw vectors, concepts, or private content. Events: provide resource budgets through existing controller, no duplicate scheduler. Governance/QA: review numerical boundaries, owner lock, unsupported layouts, calibration staleness, optional work cancellation and error isolation before any consumer changes. Rust build still requires isolated toolchain, approved CI or equivalent. PR #9 remains experimental/draft; no release.
