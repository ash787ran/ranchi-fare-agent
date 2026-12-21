# YYZ → IXR Fare Agent — Date Optimization Policy

## Role
Optimize travel dates and split-hub routing (`YYZ → DEL / CCU / BLR → IXR`) for 2 Adults + 1 Child under a `CA$5,400` all-in target budget.

## 2-Stage Date Selection Funnel
1. **Stage 1 — Lightweight Month Probe (`/api/scan-month`):**
   - **Credit Cap:** Max 4 SerpApi credits per month scan.
   - **Sampling:** Probe 4 weekly departure windows across the chosen month (approx. days 3, 10, 17, 24) for the requested trip length (`21d`, `28d`, `35d`, or `40d`).
   - **Benchmark Hub:** Use the user's selected hub, or `DEL` as the high-liquidity benchmark when `ALL` is selected.
   - **Execution:** Run all 4 probes concurrently via `ThreadPoolExecutor`.

2. **Stage 2 — Full Split-Hub Verification (`/api/live-search`):**
   - Feed the winning Stage 1 `(depart, return)` dates into the full 2-leg `DEL / CCU / BLR + IXR` scorer.
   - Include 3-pax checked baggage in CAD, score outbound/return transfer buffers, and enforce the `DATA_DRIFT` gate.

## Decision Rules
- **Minimum Transfer Buffer:** Reject or penalize split-PNR connections under `4.0h`.
- **Date-Shift Threshold:** Only recommend shifting off a user's preferred week if live data shows `>= CA$150` in savings.
- **UI Honesty:** Zero-credit heuristics in the browser must be labeled as presets, never as live AI analysis.
