# RUST-001 — Chat 3 experimental native candidate search

Status: source published, native build and runtime BLOCKED in this session. No production integration, no Windows effects. Python 3.13.5, NumPy 2.3.5, Linux x86_64; rustc, cargo, maturin unavailable, network unavailable. Native dependencies fixed to PyO3/numpy 0.26.0; build compatibility not yet demonstrated, no Cargo.lock yet.

## Contract and safety
The isolated adapter accepts complex64 matrix/query and boolean mask, no implicit dtype conversion; native fast path requires contiguous aligned arrays. Rust borrows NumPy slices without allocating another matrix, returns ordered candidate IDs and scores, or an uncertainty flag. Caller must exclude ALL writers including aliases and native threads throughout search; read-only flags and GIL are not sufficient synchronization. v1 holds GIL, no parallelism claim. No route selection, beta sampling, authority, persistence or H-MEM changes. Direct extension is experimental; do not install into operational environment. Default mode is Python; explicit native mode falls back for unavailable extension, incompatible API, unsupported layout or uncertainty. Shadow returns reference and reports mismatch. Unexpected errors remain visible. Numeric guard is a heuristic requiring differential validation; near cutoff and nonfinite fallback. No guarantee of equivalence across BLAS or general free-threaded execution. Prefer shadow-only integration after successful build and review.

## Reproduce on isolated environment
From this directory, use a separate virtualenv and Rust toolchain (MSVC on Windows). Install numpy/pytest/maturin only in that env. Do not touch operational dependencies.
```
python -m pytest -q
maturin develop --release
python -c "import brainnet_native_experiment as n; assert n.API_VERSION == 1"
python -m pytest -q
python compare.py --fraction .05
python compare.py --fraction .2
python compare.py --fraction .8
python cache_study.py
```
Set OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1 before timing (PowerShell: $env:OPENBLAS_NUM_THREADS="1"; $env:OMP_NUM_THREADS="1"). Confirm backends include rust and inspect skipped tests; import check mandatory. A fallback timing is NOT a Rust timing. Repeat with multiple thread budgets and record Python/Rust/compiler/BLAS versions, peak RSS, CPU, p95, build/invalidation cost and mutation synchronization. If build fails record exact error. Do not enable native in kernel.

## Actual measurements in this session
Local test_experiment.py: 6 passed, 1 skipped (extension unavailable), 0.29 s; concurrent read-only NumPy: 32 requests on 4 workers. No native concurrency, Windows, production locking, cancellation or full P-DAG regression. Local Python files were compared by Git blob hash on publication (see issue checkpoint).

Synthetic workload: 1000 vectors of dimension 10000, seed 42, 4 queries, 20 rounds, randomized method order, BLAS/OMP=1. Matrix payload 80 MB. Median/p95 in ms, build cost excluded from search.
| Eligible | dense | compact | snapshot build ms | extra bytes | native requested (fallback) median/p95 |
|---:|---:|---:|---:|---:|---:|
|53|2.8985/3.3492|0.2113/0.3431|1.0020|4240424|3.1109/3.5720|
|198|2.8724/3.2847|0.6452/0.8093|2.6667|15841584|3.0804/3.5326|
|791|3.0359/3.4845|2.7347/3.4751|8.5956|63286328|3.2362/4.0782|

All 240 native-requested timed calls returned numpy_unavailable. No measured speedup from Rust. Snapshot break-even varies with density and update frequency; for 53/198/791 eligible, theoretical break-even ~1/2/29 queries per rebuild, ignoring invalidation/locking. Peak RSS/CPU not measured. Do not use these figures as operational gains.

## Phase and cache investigation
64 unit phasor vectors, 10000 dims: complex64 5120000 bytes vs uint16 1280000 (75% less payload), max complex absolute error 4.79655e-5. Negative test: phase quantization moved .69999 across .70, changing dense eligibility on this platform. Lossy codec must not replace authoritative data or exact selection. Consider coarse retrieval only after recall/error bounds and exact re-ranking; never quantize nonunit or learned vectors indiscriminately.

FHRR labelled vector generation derives SHA256 first 8 bytes little-endian seed, NumPy default_rng then float32 phases and complex64. Preserve generator version and identity; Rust RNG alone is not bitwise equivalent. Regenerate only deterministic label vectors, not learned schemas/trajectories or arbitrary vectors. LRU byte cap is an experiment, not implemented in production. Offline synthetic trace (10000 keys, 50000 accesses) gives:
| Cap | Payload | uniform hit rate | skewed hit rate |
|---:|---:|---:|---:|
|5000|400 MB|47.07%|88.88%|
|838|67.04 MB|8.49%|75.91%|
|419|33.52 MB|4.24%|68.90%|
No measured real cache hit rate, overhead, regeneration cost or RSS. Request aggregate hit/miss/eviction counters and byte budgets from memory/P63 before tuning. Preserve all originals, H-MEM provenance, P-DAG masks and identity semantics. Consider dynamic allocation of active rows before quantization.

## Review request
P63/Memória/Governança/QA: review source by SHA, validate native build in isolated Linux and Windows environments, review locking and numeric edge cases (empty/nonfinite/threshold/strides/aliases/mutation), measure native vs both NumPy alternatives including peak RSS. No merge or production enablement until review and integrated evidence. If CI needed, coordinator authorizes dedicated workflow path; no workflow or shared file edited here.
