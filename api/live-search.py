import json
import os
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler


def get_live_fx_to_cad() -> dict:
    rates = {"CAD": 1.0, "USD": 1.39, "INR": 0.0165, "EUR": 1.50}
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


def fetch_serpapi(api_key: str, origin: str, dest: str, depart: str, ret: str, adults: int, children: int) -> dict:
    params = {
        "engine": "google_flights",
        "api_key": api_key,
        "departure_id": origin,
        "arrival_id": dest,
        "outbound_date": depart,
        "return_date": ret,
        "adults": str(adults),
        "children": str(children),
        "currency": "CAD",
        "gl": "ca",
        "hl": "en",
    }
    url = "https://serpapi.com/search.json?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=18) as resp:
        return json.loads(resp.read().decode("utf-8"))


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        depart = qs.get("depart", ["2027-10-23"])[0]
        ret = qs.get("return", ["2027-11-20"])[0]
        adults = int(qs.get("adults", ["2"])[0])
        children = int(qs.get("children", ["1"])[0])
        raw_hub = qs.get("hub", ["ALL"])[0].upper()
        hub = "ALL" if raw_hub.startswith("ALL") else raw_hub[:3]
        hubs_to_query = ["DEL", "CCU", "BLR", "BOM", "HYD"] if hub == "ALL" else [hub]

        fx_rates = get_live_fx_to_cad()
        api_key = os.getenv("SERPAPI_KEY", "").strip()

        results = []
        mode = "fallback_baseline"

        if api_key:
            try:
                per_hub_limit = 2 if hub == "ALL" else 3
                for target_hub in hubs_to_query:
                    payload = fetch_serpapi(api_key, "YYZ", target_hub, depart, ret, adults, children)
                    flights_pool = (payload.get("best_flights") or []) + (payload.get("other_flights") or [])
                    for idx, item in enumerate(flights_pool[:per_hub_limit], 1):
                        price = float(item.get("price") or 0)
                        legs = item.get("flights") or []
                        carriers = ", ".join(sorted({l.get("airline", "") for l in legs if l.get("airline")})) or f"Carrier via {target_hub}"
                        if price > 0:
                            results.append({
                                "option_id": f"{target_hub}-LIVE-{idx}",
                                "hub": target_hub,
                                "structure": "split_hub",
                                "carriers": f"{carriers} + Domestic IXR",
                                "base_fare_cad_3pax": round(price, 2),
                                "bag_addon_cad_3pax": 180.0,
                                "outbound_buffer_hrs": 4.5,
                                "return_buffer_hrs": 5.0,
                            })
                if results:
                    mode = "serpapi_live"
            except Exception as exc:
                mode = f"fallback_after_error:{type(exc).__name__}"

        body = json.dumps({
            "mode": mode,
            "query": {
                "origin": "YYZ",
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
