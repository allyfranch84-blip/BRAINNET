# Rust/native performance — isolated baseline

Base: 084b887f3653349b782d9b2095481dde2bad9c92. Benchmark commit: 9d40b8c71e6bd7fcdca8abec5d4961f52ff4edf2. No production imports, databases or dependencies changed.

## Finding
P-DAG find_myelinated_path computes similarity for every allocated active row before excluding non-myelinated, inactive and teacher-verified rows. An experimental prefiltered contiguous snapshot preserves eligible row IDs and cutoff 0.70. It does not implement route selection, beta sampling, authority, persistence, concurrency or a production cache. Its extra copy consumes memory and must be invalidated on every relevant mutation. Do not deploy as-is.

## Reproduction
From repo root, with NumPy installed:
```powershell
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
python benchmarks/rust_native/pdag_baseline.py --nodes 128 --repeats 20
python benchmarks/rust_native/pdag_baseline.py --nodes 1000 --repeats 20
```
Executed in isolated Linux x86_64, NumPy 2.3.5, seed 42, dimension 10000. Not Windows or operational hardware. Script Git blob 9131b8596a05a2b005847aac02e501c0a1059564.
Both runs passed synthetic candidate ID and score parity for selected, empty, full masks and probes around cutoff (not exactly at cutoff).

| Nodes | Eligible | Dense median / p95 ms | Compact median / p95 ms | Build ms | Extra snapshot bytes |
|---:|---:|---:|---:|---:|---:|
|128|32|0.1574 / 0.2383|0.0452 / 0.0626|0.2497|2560256|
|1000|200|2.7393 / 3.0780|0.2398 / 0.3723|2.7936|16001600|

60 samples per path/run. Fixed snapshot, warm-up, repeated synthetic queries, fixed ordering of benchmark paths. Approximate median ratios 3.5x and 11.4x; not whole-system acceleration, no Rust executed. Build latency excluded from query timing; high eligibility or frequent updates may erase benefit. Peak RSS not measured. Scores near exact cutoff, nonfinite input, cancellation, mutation, variable thread budgets and full P-DAG behavior remain untested.

## Next gates
1. Measure real eligible density and update frequency via approved aggregate telemetry, without collecting private memory.
2. Compare dense BLAS, prefiltered snapshot, direct masked native kernel without a copy. Use randomized order, cold/warm timings, peak RSS and total lifecycle cost.
3. Preserve existing complex64 representation, RNG/identity, ordered candidate IDs and exact route semantics; fallback on numerical uncertainty, no autonomous actions or policy changes.
4. Optional PyO3 extension behind explicit opt-in and Python fallback, no automatic install. Require Linux/Windows builds, differential tests and integrated benchmarks before promotion.
5. Coordinate shared files and contracts with P63, memory and VibeOS before any production edit. No operational branch push or restart.
