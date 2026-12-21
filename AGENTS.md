# AGENTS.md — ranchi-fare-agent

## Project Goal
Family fare arbitrage engine for **YYZ ↔ IXR** (2 adults + 1 child) that outperforms standard OTAs by joining real international (`YYZ → Hub`) and domestic (`Hub → IXR`) legs across split PNRs, converting live FX (`INR → CAD`), and scoring total cost + baggage + transfer risk.

## Architecture
- `api/live-search.py`: Vercel Python serverless endpoint. Calls SerpApi Google Flights for both `YYZ → Hub` (CAD) and `Hub → IXR` (INR), fetches live FX from `open.er-api.com`, joins legs, computes real transfer buffer hours from timestamps, and returns ranked itineraries.
- `index.html`: Static dashboard hosted on Vercel. Calls `/api/live-search`, renders `● LIVE FLIGHT DATA (SerpApi)` vs `Fallback Baseline`, hub highlight cards, verdict (`BUY`, `HOLD & VERIFY`, `WAIT`), and consolidator handoff brief.
- `fare_agent.py` / `fetch_live_fares.py`: Automated batch script run by `.github/workflows/fare_watch.yml` to track price history.

## Hard Constraints & Rules
1. **Free-tier quota:** SerpApi free tier is **250 searches/month**. Each hub check in two-leg mode costs **2 credits** (`YYZ→Hub` + `Hub→IXR`).
   - `hub=ALL` queries top 3 hubs (`BLR`, `DEL`, `CCU`) = **6 credits** per click (instead of 10).
2. **Scoring Formula:**
   - `base_fare_cad_3pax = intl_fare_cad + dom_fare_cad`
   - `bag_addon_cad_3pax = 55.0 * pax_count` (split-PNR domestic 15kg vs international 23kg friction)
   - `risk_penalty_cad`: penalizes `outbound_buffer_hrs < 4.0` (`$140/hr`), `return_buffer_hrs < 5.0` (`$220/hr`), and `DEL` terminal transfer friction (`+$65`).
   - `effective_cost_cad = base_fare_cad_3pax + bag_addon_cad_3pax`
   - `score = effective_cost_cad + risk_penalty_cad`
3. **Fallback behavior:** If `SERPAPI_KEY` is missing or dates return empty (e.g., >11 months out), return `"mode": "fallback_baseline"` with live `fx_to_cad`. Never expose `SERPAPI_KEY` client-side.
