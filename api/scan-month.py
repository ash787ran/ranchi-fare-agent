import calendar
import json
import os
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler


def build_candidates(year: int, month: int, trip_days: int):
    last_day = calendar.monthrange(year, month)[1]
    anchors = [3, 10, 17, 24]
    seen = set()
    windows = []
    for day in anchors:
        d = date(year, month, min(day, last_day))
        # Nudge lightly toward Tue(1)/Wed(2) if still in the same month
        for _ in range(3):
            if d.weekday() in (1, 2):
                break
            nxt = d + timedelta(days=1)
            if nxt.month == month:
                d = nxt
        if d.isoformat() in seen:
            continue
        seen.add(d.isoformat())
        ret = d + timedelta(days=trip_days)
        windows.append((d.isoformat(), ret.isoformat()))
    return windows[:4]


def probe_window(api_key: str, hub: str, depart_str: str, return_str: str, adults: int, children: int):
    params = {
        "engine": "google_flights",
        "departure_id": "YYZ",
        "arrival_id": hub,
        "outbound_date": depart_str,
        "return_date": return_str,
        "currency": "CAD",
        "hl": "en",
        "type": "1",
        "adults": str(adults),
        "children": str(children),
        "api_key": api_key,
    }
    url = "https://serpapi.com/search.json?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "ranchi-fare-agent/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=18) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"depart": depart_str, "return": return_str, "price_cad": None, "error": str(exc)}

    flights = (data.get("best_flights") or []) + (data.get("other_flights") or [])
    valid = [f for f in flights if isinstance(f.get("price"), (int, float))]
    if not valid:
        return {"depart": depart_str, "return": return_str, "price_cad": None, "error": "No priced flights"}

    best = min(valid, key=lambda f: f["price"])
    legs = best.get("flights") or []
    airline = legs[0].get("airline", "Multiple") if legs else "Multiple"
    return {
        "depart": depart_str,
        "return": return_str,
        "price_cad": int(round(best["price"])),
        "airline": airline,
    }


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        month_str = (qs.get("month") or ["2027-03"])[0]
        trip_days = max(7, min(90, int((qs.get("days") or ["28"])[0])))
        adults = max(1, min(6, int((qs.get("adults") or ["2"])[0])))
        children = max(0, min(6, int((qs.get("children") or ["1"])[0])))
        raw_hub = (qs.get("hub") or ["DEL"])[0].upper()
        probe_hub = raw_hub if raw_hub in ("DEL", "CCU", "BLR") else "DEL"

        api_key = os.environ.get("SERPAPI_API_KEY") or os.environ.get("SERPAPI_KEY") or ""
        if not api_key:
            self._send_json(500, {"ok": False, "error": "SERPAPI_API_KEY not configured on server"})
            return

        try:
            year, month = [int(x) for x in month_str.split("-")[:2]]
        except Exception:
            self._send_json(400, {"ok": False, "error": "Invalid month format; expected YYYY-MM"})
            return

        windows = build_candidates(year, month, trip_days)
        results = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                pool.submit(probe_window, api_key, probe_hub, dep, ret, adults, children)
                for dep, ret in windows
            ]
            for fut in as_completed(futs):
                results.append(fut.result())

        results.sort(key=lambda r: (r["price_cad"] is None, r["price_cad"] or 10**9))
        priced = [r for r in results if r["price_cad"] is not None]
        if not priced:
            self._send_json(200, {
                "ok": False,
                "probe_hub": probe_hub,
                "credits_used": len(windows),
                "candidates": results,
                "error": "No live fares returned for the probed windows",
            })
            return

        best = priced[0]
        worst = priced[-1]
        self._send_json(200, {
            "ok": True,
            "probe_hub": probe_hub,
            "credits_used": len(windows),
            "best": best,
            "savings_vs_max_cad": worst["price_cad"] - best["price_cad"],
            "candidates": results,
        })

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
