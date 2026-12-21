# SKILLS.md — Domain Rules & Workflows

## 1. Two-Leg Graph Joiner
- Always query international leg (`YYZ → Hub`) in `CAD` (`gl=ca`) and domestic leg (`Hub → IXR`) in `INR` (`gl=in`).
- Convert domestic `INR` fares to `CAD` using live `open.er-api.com` rates on every request.
- Compute `outbound_buffer_hrs` from actual SerpApi `arrival_airport.time` (intl) to `departure_airport.time` (dom) when timestamps are present.

## 2. Hub Strategy
- Primary hubs: `BLR`, `DEL`, `CCU` (secondary: `BOM`, `HYD`).
- Prefer `BLR` or `CCU` over `DEL` when total cost is within `CA$100` to avoid Delhi terminal transfer congestion.

## 3. Verification Command
```bash
curl -s "[https://ranchi-fare-agent.vercel.app/api/live-search?depart=2027-03-10&return=2027-03-24&adults=2&children=1&hub=BLR](https://ranchi-fare-agent.vercel.app/api/live-search?depart=2027-03-10&return=2027-03-24&adults=2&children=1&hub=BLR)" | python3 -m json.tool
cd ~/Projects/ranchi-fare-agent

cat << 'EOF' > update_api.py
from pathlib import Path

p = Path("api/live-search.py")
code = p.read_text(encoding="utf-8")

code = code.replace(
    'hubs_to_query = ["DEL", "CCU", "BLR", "BOM", "HYD"] if hub == "ALL" else [hub]',
    'hubs_to_query = ["BLR", "DEL", "CCU"] if hub == "ALL" else [hub]'
)

helper = """from datetime import datetime


def parse_buffer_hrs(intl_item: dict, dom_item: dict) -> tuple:
    try:
        i_legs = intl_item.get("flights") or []
        d_legs = dom_item.get("flights") or []
        i_arr_str = i_legs[-1]["arrival_airport"]["time"]
        d_dep_str = d_legs[0]["departure_airport"]["time"]
        i_arr = datetime.strptime(i_arr_str, "%Y-%m-%d %H:%M")
        d_dep = datetime.strptime(d_dep_str, "%Y-%m-%d %H:%M")
        diff_hrs = (d_dep - i_arr).total_seconds() / 3600.0
        if 0.5 <= diff_hrs <= 24.0:
            return round(diff_hrs, 1), 5.0
    except Exception:
        pass
    return 4.5, 5.0
"""

if "def parse_buffer_hrs" not in code:
    code = code.replace(
        "from http.server import BaseHTTPRequestHandler\n",
        "from http.server import BaseHTTPRequestHandler\n" + helper + "\n",
        1
    )
    code = code.replace(
        "    out_buf = 4.5\n    ret_buf = 5.0\n    risk_penalty = compute_risk_penalty(out_buf, ret_buf, hub)\n",
        ""
    )
    code = code.replace(
        "            total_base = round(intl_cad + dom_cad, 2)",
        "            out_buf, ret_buf = parse_buffer_hrs(i_item, d_item)\n            risk_penalty = compute_risk_penalty(out_buf, ret_buf, hub)\n            total_base = round(intl_cad + dom_cad, 2)"
    )
    code = code.replace(
        "dom_options.append((d_idx, d_cad, d_carrier))",
        "dom_options.append((d_idx, d_cad, d_carrier, d_item))"
    )
    code = code.replace(
        'dom_options.append((1, round(320.0 * (pax_count / 3.0), 2), "Domestic IXR"))',
        'dom_options.append((1, round(320.0 * (pax_count / 3.0), 2), "Domestic IXR", {}))'
    )
    code = code.replace(
        "for d_idx, dom_cad, dom_carrier in dom_options:",
        "for d_idx, dom_cad, dom_carrier, d_item in dom_options:"
    )

p.write_text(code, encoding="utf-8")
print("Patched api/live-search.py")

## 4. AI Pick Scoring Rules (Family Priority)
- **Safety over pennies:** If Option A is `< CA$120` cheaper than Option B but has `< 4.0h` outbound buffer or `< 5.0h` return buffer, pick Option B.
- **Hub tie-breaker:** Between `BLR`, `CCU`, and `DEL`, prefer `BLR` or `CCU` over `DEL` when within `CA$100` to avoid Delhi terminal transfer friction with a child and checked bags.
- **Baggage reality:** Flag split-PNR domestic legs (IndiGo / Air India Express) when the international leg allows 2x23kg and domestic allows 15kg—always display all-in cost.
- **Action signal:** Recommend `BUY` when below target budget, `HOLD & VERIFY` within +8%, and `WAIT` above +8%.
