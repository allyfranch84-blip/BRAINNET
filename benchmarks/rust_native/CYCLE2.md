# RUST-001 — cycle 2: no-copy NumPy and lazy pages

User approved next development cycle. No production edits. Rust toolchain still absent (rustc, cargo, maturin not found); no Rust execution. CI authorization requested privately. These experiments compare a new NumPy alternative, not Rust. Existing PR #9 remains draft for P63.

## Reproduction
In an isolated environment with numpy, pytest, psutil; from this directory:
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -q
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python bench_paged.py
Use equivalent PowerShell env assignments on Windows.

Linux x86_64, Python 3.13.5, NumPy 2.3.5: 13 passed, 1 skipped (extension unavailable), 0.47 s. New 7 cases include 4 span mask densities, page allocation/mutation/reclamation, stable IDs, and 1 writer doing 300 mutations plus 4 readers doing 400 reads total. Lock serializes row updates/search; test does not prove simultaneous execution, correctness for mutable external query/mask, or native safety. No persistent data.

## Measurements
1000 rows, dimension 10000, complex64, seed 42, four queries, 40 measurements per method/case, randomized order. All candidate IDs/scores matched dense reference on tested queries. Span slices verified to share memory in tests; BLAS internal allocation not measured. Timings ms, median / p95; build excluded.
| Layout / eligible | spans | Dense | Compact copy | No-copy spans | Extra matrix/index bytes (compact) | Span / copy preparation ms |
|---|---:|---:|---:|---:|---:|---:|
|clustered 50|1|3.103/3.436|0.208/0.344|0.169/0.363|4000400|0.278/10.680|
|clustered 200|1|3.162/3.672|0.613/0.822|0.551/0.749|16001600|0.052/5.853|
|clustered 800|1|3.047/3.564|2.476/2.861|2.392/2.816|64006400|0.047/16.867|
|random 50|48|2.891/3.568|0.216/0.310|0.576/0.766|4000400|0.120/1.137|
|random 200|153|3.113/3.618|0.686/0.847|1.901/2.235|16001600|0.306/5.908|
|random 800|155|3.247/5.058|2.618/3.039|3.737/4.423|64006400|0.250/14.440|

CPU process-time median for dense/compact/spans: clustered 50 3.099/0.205/0.168; 200 3.158/0.612/0.545; 800 3.044/2.474/2.390; random 50 2.888/0.215/0.575; 200 3.111/0.684/1.883; 800 3.228/2.614/3.734. Process-wide RSS while snapshot held: 184.70–260.94 MB (decimal); not isolated per-method RSS or peak. One run, not robust cross-machine evidence.

Lazy pages with capacity 5000, page size 64, 100 occupied rows: clustered 10,240,128 bytes allocated payload+mask; scattered 291,843,648 bytes. Dense capacity would reserve 400,000,000 bytes for vectors alone. RSS before/after clustered 196,935,680/196,943,872; scattered 196,943,872/302,153,728 (same process, prior allocations retained, demand paging). Both stores released all pages logically after removals, not a guarantee RSS returns to OS. Fragmentation radically reduces benefit; do not assume page size 64 is optimal. Stable IDs and ownership can be preserved; no persistence or migration implemented.

## Decision
Do not select one universal backend. Contiguous sparse mask may favor spans; fragmented masks may favor dense or compact; compare native after build. No deployment thresholds inferred from synthetic traces. Exact-cutoff rounding may differ across BLAS kernels, so alternative algorithms remain experimental and require shadow comparison. Investigate smaller pages/indirection, measure real aggregate occupancy and mutation frequencies with P63/Memória, and preserve identity and evidence. No production activation.
