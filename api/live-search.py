import json
import os
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler
from datetime import datetime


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


# Typical Indian domestic checked-baggage allowance is 15 kg; international long-haul is often 23 kg per piece.
# When splitting PNRs, factor extra domestic baggage cost for the party + transfer risk penalty.
DOMESTIC_BAG_PENALTY_PER_PAX_CAD = 55.0
OUTBOUND_MIN_BUFFER_HRS = 4.0
RETURN_MIN_BUFFER_HRS = 5.0


def get_live_fx_to_cad() -> dict:
    rates = {"CAD": 1.0, "USD": 1.39, "INR": 0.0156, "EUR": 1.50}
    try:
        with urllib.request.urlopen("https://open.er-api.com/v6/latest/CAD", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            r = data.get("rates") or {}
            if r.get("USD"):
                rates["USD"] = round(1.0 / float(r["USD"]), 4)
            if r.get("INR"):
                rates["INR"] = round(1.0 / float(r["INR"]), 5)
            if r.get("EUR"):
                rates["EUR"] = round(1.0 / float(r["EUR"]), 4)
    except Exception:
        pass
    return rates


def fetch_serpapi_flights(
    api_key: str,
    origin: str,
    dest: str,
    depart: str,
    ret: str,
    adults: int,
    children: int,
    currency: str = "CAD",
) -> dict:
    params = {
        "engine": "google_flights",
        "api_key": api_key,
        "departure_id": origin,
        "arrival_id": dest,
        "outbound_date": depart,
        "return_date": ret,
        "adults": str(adults),
        "children": str(children),
        "currency": currency,
        "gl": "ca" if currency == "CAD" else "in",
        "hl": "en",
    }
    url = "https://serpapi.com/search.json?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=18) as resp:
        return json.loads(resp.read().decode("utf-8"))


def compute_risk_penalty(out_buf: float, ret_buf: float, hub: str) -> float:
    penalty = 0.0
    if out_buf < OUTBOUND_MIN_BUFFER_HRS:
        penalty += (OUTBOUND_MIN_BUFFER_HRS - out_buf) * 140.0
    if ret_buf < RETURN_MIN_BUFFER_HRS:
        penalty += (RETURN_MIN_BUFFER_HRS - ret_buf) * 220.0
    if hub == "DEL":
        penalty += 65.0  # Terminal transfer / congestion friction buffer
    return round(penalty, 2)


def join_and_score_itineraries(
    intl_items: list,
    dom_items: list,
    hub: str,
    pax_count: int,
    inr_to_cad: float,
) -> list:
    scored = []
    # Domestic round-trip options in INR -> CAD
    dom_options = []
    for d_idx, d_item in enumerate(dom_items[:2], 1):
        d_raw = float(d_item.get("price") or 0)
        if d_raw <= 0:
            continue
        d_cad = round(d_raw * inr_to_cad, 2)
        d_legs = d_item.get("flights") or []
        d_carrier = ", ".join(sorted({l.get("airline", "") for l in d_legs if l.get("airline")})) or "IndiGo / Air India"
        dom_options.append((d_idx, d_cad, d_carrier, d_item))

    if not dom_options:
        dom_options.append((1, round(320.0 * (pax_count / 3.0), 2), "Domestic IXR", {}))

    bag_addon = round(DOMESTIC_BAG_PENALTY_PER_PAX_CAD * pax_count, 2)

    for i_idx, i_item in enumerate(intl_items[:2], 1):
        intl_cad = float(i_item.get("price") or 0)
        if intl_cad <= 0:
            continue
        i_legs = i_item.get("flights") or []
        intl_carrier = ", ".join(sorted({l.get("airline", "") for l in i_legs if l.get("airline")})) or f"Carrier via {hub}"

        for d_idx, dom_cad, dom_carrier, d_item in dom_options:
            out_buf, ret_buf = parse_buffer_hrs(i_item, d_item)
            risk_penalty = compute_risk_penalty(out_buf, ret_buf, hub)
            total_base = round(intl_cad + dom_cad, 2)
            effective_cost = round(total_base + bag_addon, 2)
            score = round(effective_cost + risk_penalty, 2)
            scored.append({
                "option_id": f"{hub}-I{i_idx}D{d_idx}",
                "hub": hub,
                "structure": "split_pnr_joined",
                "carriers": f"{intl_carrier} + {dom_carrier}",
                "intl_fare_cad": round(intl_cad, 2),
                "dom_fare_cad": dom_cad,
                "base_fare_cad_3pax": total_base,
                "bag_addon_cad_3pax": bag_addon,
                "risk_penalty_cad": risk_penalty,
                "effective_cost_cad": effective_cost,
                "score": score,
                "outbound_buffer_hrs": out_buf,
                "return_buffer_hrs": ret_buf,
            })

    scored.sort(key=lambda x: x["score"])
    return scored[:3]


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        depart = qs.get("depart", ["2027-10-23"])[0]
        ret = qs.get("return", ["2027-11-20"])[0]
        adults = max(1, int(qs.get("adults", ["2"])[0]))
        children = max(0, int(qs.get("children", ["1"])[0]))
        pax_count = adults + children

        raw_hub = qs.get("hub", ["BLR"])[0].upper()
        hub = "ALL" if raw_hub.startswith("ALL") else raw_hub[:3]
        hubs_to_query = ["BLR", "DEL", "CCU"] if hub == "ALL" else [hub]

        fx_rates = get_live_fx_to_cad()
        inr_to_cad = float(fx_rates.get("INR", 0.0156))
        api_key = os.getenv("SERPAPI_KEY", "").strip()

        results = []
        mode = "fallback_baseline"

        if api_key:
            try:
                for target_hub in hubs_to_query:
                    intl_payload = fetch_serpapi_flights(
                        api_key, "YYZ", target_hub, depart, ret, adults, children, currency="CAD"
                    )
                    intl_pool = (intl_payload.get("best_flights") or []) + (intl_payload.get("other_flights") or [])

                    dom_payload = fetch_serpapi_flights(
                        api_key, target_hub, "IXR", depart, ret, adults, children, currency="INR"
                    )
                    dom_pool = (dom_payload.get("best_flights") or []) + (dom_payload.get("other_flights") or [])

                    joined = join_and_score_itineraries(intl_pool, dom_pool, target_hub, pax_count, inr_to_cad)
                    results.extend(joined)

                results.sort(key=lambda x: x["score"])
                if hub == "ALL":
                    results = results[:6]
                if results:
                    mode = "serpapi_live_two_leg"
            except Exception as exc:
                mode = f"fallback_after_error:{type(exc).__name__}"

        body = json.dumps({
            "mode": mode,
            "query": {
                "origin": "YYZ",
                "destination": "IXR",
                "hub": hub,
                "depart": depart,
                "return": ret,
                "adults": adults,
                "children": children,
            },
            "fx_to_cad": fx_rates,
            "live_results": results,
        })

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))
