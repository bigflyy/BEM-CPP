# Speedup review of BEM-CPP (branch `speedup/default-path`)

Status: draft of 2026-12-10, 22:30. Items marked "not yet measured on a GPU" are compiled but unverified.

Scope: the Muller GPU T-matrix path, `./bem solve --method muller --task analytic-average`, on the SciIce
hexagonal column (m = 1.3116). The accuracy gates are unchanged: same strict residual tolerance, same symmetry
audits, same output order.

## 1. The advertised front end does not converge at realistic sizes

`./bem solve --method muller --task analytic-average --shape sciice-column --ka 5 --ref 3 --L 16` (default
tolerance 1e-5) fails on its first packet on an RTX 4070 (CUDA 12.5): the full-precision residual stays at 2.4e-5
for 1000 iterations while the projected residual reaches 2e-6, and the builder stops with "modal solve rejected".
Explicit `--symmetry d6h` (the README example) behaves the same.

- Upstream validated this front end only at ka = 0.7, ref 0, L = 3: 648 unknowns, no far field
  (`benchmarks/unified_frontend_20261116/report.json`).
- All timings in the README come from another launcher, `scripts/run_large_tmatrix.py`, which sets about 35 tuned
  solver settings per mesh level (`solver_profile(ref)`, `--fast-mlfma`), among them `BEM_FMM_L2P_FP32=0` and
  `BEM_FMM_PHASE_CACHE=0`. `scripts/bem_cli.py` passes none of them.
- Likely cause (diagnostic pending): the "strict FP64" action keeps the FP32 leaf-phase cache and the FP32
  local-to-point step in its far field (`src/fmm.cu`, `evaluate_vector_actions_pair_batch3_device`: `cache_phase`
  and `request_l2p_fp32` ignore `force_pair_fp64`). A residual evaluated with FP32 rounding has a floor that
  iterative refinement cannot cross.

Change (not yet measured on a GPU): the strict action now uses FP64 phases and FP64 L2P; the working iterations
keep the FP32 steps. `BEM_FMM_STRICT_FAR_FP64=0` restores the old behaviour.

## 2. Where the time goes (the owner's saved runs, RTX 3090 Ti)

Summed per-packet fields of `runs/*/summary.json` on the remote PC:

| Run | Total | Strict checks | Iterations | Incident fields | Far field |
|---|---:|---:|---:|---:|---:|
| ka=20 ref5 L36, FP64 strict | 3655 s | 2036 s (5.95 s each) | 1284 s (0.225 s each) | 336 s | 111 s |
| ka=20 ref5 L36 Plate, double-single strict | 1435 s | 281 s (0.82 s each) | 945 s (0.171 s each) | 278 s | 85 s |
| ka=40 ref6 L65, prepared FFT | 13256 s | 6092 s | 3513 s | 4672 s | 1964 s |

Each right-hand side needed 1.1 to 1.6 strict checks at the production tolerance of 3e-5.

## 3. Changes on this branch

| Change | Effect | Evidence |
|---|---|---|
| Front end uses the separable incident cache, the native packet kernels and prefetch (under 1 GiB of buffers) | incident fields 3.87 s -> 0.375 s per packet (330k points, 12 modes), and prepared while the GPU solves | `speedup/bench_incident.py`, difference 6e-15 |
| Front end asks for a far-field grid sized to the field's bandwidth (`reduced_band`) | 0.40-0.54x directions at ka 5-20, 0.30x at ka = 80; far field and projection scale with it | `speedup/check_angular_band.py`, coefficient difference <= 7e-14; `tests/test_angular_band.py` |
| Tiled far-field GPU kernel (one direction per thread, points through shared memory, FP64 tile-centre phase) | expected several times faster and more accurate than the FP32 kernel | not yet measured on a GPU |
| Strict action with a true FP64 far field | expected to remove the stall of section 1 | not yet measured on a GPU |

Plans saved by the old front end replay their original command, so existing checkpoints can be continued.

## 4. Not done yet

- Compare the front end's settings with the production profile on the same case and adopt what is faster.
- Fuse the two currents in the double-single strict near field (the kernel runs twice per medium today; about
  20 % of that pass).
- Before/after timing at ka = 20 on the RTX 3090 Ti.
