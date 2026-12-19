import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from typing import List

OUT_FILE = Path("data/live_candidates.json")


def fetch_serpapi_roundtrip(
    api_key: str,
    departure_id: str,
    arrival_id: str,
    outbound_date: str,
    return_date: str,
    adults: int = 2,
    children: int = 1,
    currency: str = "CAD",
) -> dict:
    params = {
        "engine": "google_flights",
        "api_key": api_key,
        "departure_id": departure_id,
        "arrival_id": arrival_id,
        "outbound_date": outbound_date,
        "return_date": return_date,
        "adults": str(adults),
        "children": str(children),
        "currency": currency,
        "gl": "ca",
        "hl": "en",
    }
    url = "https://serpapi.com/search.json?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_candidates_from_serpapi(api_key: str) -> List[dict]:
    depart = os.getenv("TRIP_DEPART", "2027-10-23")
    ret = os.getenv("TRIP_RETURN", "2027-11-20")
    adults = int(os.getenv("PAX_ADULTS", "2"))
    children = int(os.getenv("PAX_CHILDREN", "1"))
    currency = os.getenv("TRIP_CURRENCY", "CAD")

    hubs = [
        ("BLR", "KLM / IndiGo via BLR", 5.0, 5.0, 120.0),
        ("DEL", "Air Canada / Air India via DEL", 4.0, 4.8, 90.0),
        ("CCU", "Lufthansa / Partner via CCU", 3.5, 4.2, 150.0),
        ("BOM", "Air France / Partner via BOM", 4.2, 4.5, 130.0),
        ("HYD", "Lufthansa / IndiGo via HYD", 4.5, 4.8, 120.0),
    ]

    candidates = []
    for hub, label, out_buf, ret_buf, bag_est in hubs:
        try:
            payload = fetch_serpapi_roundtrip(
                api_key=api_key,
                departure_id="YYZ",
                arrival_id=hub,
                outbound_date=depart,
                return_date=ret,
                adults=adults,
                children=children,
                currency=currency,
            )
            results = (payload.get("best_flights") or []) + (payload.get("other_flights") or [])
            for idx, top in enumerate(results[:2], 1):
                price = float(top.get("price") or 0.0)
                flights = top.get("flights") or []
                airlines = ", ".join(sorted({f.get("airline", "") for f in flights if f.get("airline")})) or label
                if price > 0:
                    candidates.append({
                        "option_id": f"{hub}-LIVE-{idx}",
                        "hub": hub,
                        "structure": "split_hub",
                        "carriers": f"{airlines} + Domestic IXR",
                        "depart_date": depart,
                        "return_date": ret,
                        "outbound_buffer_hrs": out_buf,
                        "return_buffer_hrs": ret_buf,
                        "base_fare": price,
                        "bag_addon": bag_est,
                        "currency": currency,
                    })
        except Exception as exc:
            print(f"[warn] SerpApi fetch failed for YYZ->{hub}: {exc}")

    return candidates[:7]


def main() -> None:
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    raw_quotes_path = os.getenv("RAW_QUOTES_JSON")
    serpapi_key = os.getenv("SERPAPI_KEY", "").strip()

    if raw_quotes_path and Path(raw_quotes_path).exists():
        candidates = json.loads(Path(raw_quotes_path).read_text(encoding="utf-8"))
        source_mode = f"file:{raw_quotes_path}"
    elif serpapi_key:
        candidates = build_candidates_from_serpapi(serpapi_key)
        source_mode = "serpapi:google_flights"
    else:
        candidates = [
            {
                "option_id": "BLR-SPLIT-KL-6E",
                "hub": "BLR",
                "structure": "split_hub",
                "carriers": "KLM (YYZ-BLR) + IndiGo (BLR-IXR)",
                "depart_date": "2027-10-23",
                "return_date": "2027-11-20",
                "outbound_buffer_hrs": 5.5,
                "return_buffer_hrs": 5.0,
                "base_fare": 5120.0,
                "bag_addon": 240.0,
                "currency": "CAD",
            },
            {
                "option_id": "DEL-SPLIT-AC-6E",
                "hub": "DEL",
                "structure": "split_hub",
                "carriers": "Air Canada (YYZ-DEL) + IndiGo (DEL-IXR)",
                "depart_date": "2027-10-23",
                "return_date": "2027-11-20",
                "outbound_buffer_hrs": 4.5,
                "return_buffer_hrs": 5.2,
                "base_fare": 5290.0,
                "bag_addon": 210.0,
                "currency": "CAD",
            },
            {
                "option_id": "CCU-SPLIT-LH-6E",
                "hub": "CCU",
                "structure": "split_hub",
                "carriers": "Lufthansa (YYZ-CCU) + IndiGo (CCU-IXR)",
                "depart_date": "2027-10-23",
                "return_date": "2027-11-20",
                "outbound_buffer_hrs": 4.0,
                "return_buffer_hrs": 4.5,
                "base_fare": 5340.0,
                "bag_addon": 240.0,
                "currency": "CAD",
            },
            {
                "option_id": "BOM-SPLIT-AF-AI",
                "hub": "BOM",
                "structure": "split_hub",
                "carriers": "Air France (YYZ-BOM) + Air India (BOM-IXR)",
                "depart_date": "2027-10-23",
                "return_date": "2027-11-20",
                "outbound_buffer_hrs": 4.8,
                "return_buffer_hrs": 4.6,
                "base_fare": 5460.0,
                "bag_addon": 180.0,
                "currency": "CAD",
            },
            {
                "option_id": "BLR-SINGLE-KL",
                "hub": "BLR",
                "structure": "single_pnr",
                "carriers": "KLM / IndiGo (codeshare)",
                "depart_date": "2027-10-23",
                "return_date": "2027-11-20",
                "outbound_buffer_hrs": 4.5,
                "return_buffer_hrs": 5.0,
                "base_fare": 5890.0,
                "bag_addon": 0.0,
                "currency": "CAD",
            },
            {
                "option_id": "HYD-SPLIT-LH-IX",
                "hub": "HYD",
                "structure": "split_hub",
                "carriers": "Lufthansa (YYZ-HYD) + Air India Express (HYD-IXR)",
                "depart_date": "2027-10-23",
                "return_date": "2027-11-20",
                "outbound_buffer_hrs": 4.2,
                "return_buffer_hrs": 4.5,
                "base_fare": 5580.0,
                "bag_addon": 240.0,
                "currency": "CAD",
            },
            {
                "option_id": "DEL-SINGLE-AC-AI",
                "hub": "DEL",
                "structure": "single_pnr",
                "carriers": "Air Canada / Air India",
                "depart_date": "2027-10-23",
                "return_date": "2027-11-20",
                "outbound_buffer_hrs": 3.8,
                "return_buffer_hrs": 4.8,
                "base_fare": 6150.0,
                "bag_addon": 0.0,
                "currency": "CAD",
            },
        ]
        source_mode = "fallback_baseline"

    OUT_FILE.write_text(json.dumps(candidates, indent=2), encoding="utf-8")
    print(f"Wrote {len(candidates)} candidates to {OUT_FILE} (mode={source_mode})")


if __name__ == "__main__":
    main()
