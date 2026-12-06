# RUST-PERF-01: total cost and process memory

Exact base 501359471384c2fdf1b7127bb65c4aadbd38d377. No extension changes, no production wiring. Codex reported 59/59 native suite on Windows for that base; not independently reproduced here.

New measure_resources.py compares dense, compact, and opt-in actual native adapter in separate subprocesses per case, synthetic immutable complex64 matrix and rotating eligibility masks, 5/20/80% initial eligibility, clustered/dispersed masks, cache rebuild every 0/8/1 queries (0 = build once). Rebuild creates replacement before releasing old snapshot. Reports elapsed query/build/end-to-end, total process CPU time within measured intervals, baseline/end/sampled RSS and OS high-water, retained snapshot payload, per-route timings and counts, validates all IDs and scores against dense. Native mode requires real module, API version, at least one rust receipt in every case, rejects unexpected fallbacks, separates numpy_uncertain. No timing of reference verification, imports or initial matrix allocation. Process high-water includes initialization, RSS samples can miss transient peaks. No matrix mutation, operational trace, contention, memory budget or universal parity claims. Sequential method order can bias timing; repeat on hardware with alternate orders in QA. Single backend mode is a diagnostic and does not independently compare outputs.

## Actual Linux evidence

Python 3.13.5, NumPy 2.3.5, psutil 7.2.2, BLAS/OMP/MKL=1. Adapter blob 1cf9151864fbbf7035cf5408aa6042602a7f0625 equals base. New script blob a46539975da994d3f9bf85fbeb5430558edf6650. Smoke command `python measure_resources.py --nodes 32 --dim 64 --samples 10`: 18 cases, 360 queries (180 cross-backend comparisons), all IDs equal and scores within rtol=1e-5 atol=1e-6. Default full run exceeded session execution limit; no complete results from that run. Targeted single-process invocations, with thread env fixed, 1000x10000, 20 queries/backend, dispersed, seed42:
    
| initial fraction, rebuild | backend | query median/p95 ms | build count/median ms | end-to-end total ms | CPU total ms | peak process bytes | retained snapshot bytes |
|---|---|---:|---:|---:|---:|---:|---:|
| .2, every 8 | dense | 2.4007/2.7843 | 0/- | 48.906281 | 48.917838 | 183754752 | 0 |
| .2, every 8 | compact | .2657/.4929 | 3/4.4131 | 17.588830 | 17.596171 | 212713472 | 16001600 |
| .8, every 1 | dense | 2.3889/2.7875 | 0/- | 49.505375 | 49.380182 | 183730176 | 0 |
| .8, every 1 | compact | 2.0984/2.2287 | 20/8.3283 | 224.411981 | 224.240235 | 308715520 | 64006400 |

40 cross-backend outputs explicitly compared after targeted workers, exact IDs and toleranced scores. Peak includes initialization. CPU total sums timed intervals, not whole process lifetime. No native module available in this Linux session. Windows Rust CPU/RAM and performance crossover remain pending. No SIMD or precision guard changes before profiling.

## Windows next step

Use existing authorized ignored local dev directory and exact Git SHA. Create fresh disposable venv, install pinned NumPy 2.3.5, psutil, pytest, Maturin; build wheel from exact source with MSVC configured; install only in disposable venv. Run full pytest with BRAINNET_REQUIRE_NATIVE=1. Then run `python measure_resources.py --include-native --samples 20` in that venv, capture complete JSON, repeat with --samples 80 and additional seeds if feasible. Do not use operational Python. If full run is interrupted, record targeted worker results with identical parameters and verify output IDs/scores against dense; no fabricated partial totals. Retain JSON, tool versions, compiler flags, lockfile and wheel digest in ignored dev area. Review before any native optimization or activation; P0 Python does not depend on these results.
