import json
import os
import statistics
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List

DATA_DIR = Path("data")
HISTORY_FILE = DATA_DIR / "fare_history.json"
LATEST_FILE = DATA_DIR / "latest_decision.json"


@dataclass
class RouteOption:
    option_id: str
    hub: str                  # BLR, DEL, or CCU
    structure: str            # "single_pnr" or "split_hub"
    carriers: str             # e.g., "KL / 6E" or "LH / AI"
    depart_date: str
    return_date: str
    layover_buffer_hrs: float
    base_fare_cad_3pax: float # Total for 2 adults + 1 child
    bag_addon_cad_3pax: float # Estimated extra baggage cost for 3 travelers
    hassle_penalty_cad: float # Risk penalty for short buffers / extra hops
    effective_cost_cad: float = 0.0
    score: float = 0.0


def compute_effective_metrics(opt: RouteOption, preferred_hub: str = "BLR") -> RouteOption:
    buffer_penalty = 0.0
    if opt.layover_buffer_hrs < 2.5:
        buffer_penalty = 650.0
    elif opt.layover_buffer_hrs < 3.5:
        buffer_penalty = 250.0

    hub_bonus = -120.0 if opt.hub == preferred_hub else (-60.0 if opt.hub == "DEL" else 0.0)

    opt.hassle_penalty_cad = round(buffer_penalty, 2)
    opt.effective_cost_cad = round(opt.base_fare_cad_3pax + opt.bag_addon_cad_3pax, 2)
    opt.score = round(opt.effective_cost_cad + opt.hassle_penalty_cad + hub_bonus, 2)
    return opt


def load_sample_candidates() -> List[RouteOption]:
    raw = [
        RouteOption(
            option_id="BLR-SINGLE-KL",
            hub="BLR",
            structure="single_pnr",
            carriers="KLM / IndiGo (codeshare)",
            depart_date="2027-10-23",
            return_date="2027-11-20",
            layover_buffer_hrs=4.5,
            base_fare_cad_3pax=5890.0,
            bag_addon_cad_3pax=0.0,
            hassle_penalty_cad=0.0,
        ),
        RouteOption(
            option_id="BLR-SPLIT-KL-6E",
            hub="BLR",
            structure="split_hub",
            carriers="KLM (YYZ-BLR) + IndiGo (BLR-IXR)",
            depart_date="2027-10-23",
            return_date="2027-11-20",
            layover_buffer_hrs=5.5,
            base_fare_cad_3pax=5120.0,
            bag_addon_cad_3pax=240.0,
            hassle_penalty_cad=0.0,
        ),
        RouteOption(
            option_id="DEL-SINGLE-AC-AI",
            hub="DEL",
            structure="single_pnr",
            carriers="Air Canada / Air India",
            depart_date="2027-10-23",
            return_date="2027-11-20",
            layover_buffer_hrs=3.8,
            base_fare_cad_3pax=6150.0,
            bag_addon_cad_3pax=0.0,
            hassle_penalty_cad=0.0,
        ),
        RouteOption(
            option_id="CCU-SPLIT-LH-IX",
            hub="CCU",
            structure="split_hub",
            carriers="Lufthansa (YYZ-CCU) + Air India Express (CCU-IXR)",
            depart_date="2027-10-23",
            return_date="2027-11-20",
            layover_buffer_hrs=2.0,
            base_fare_cad_3pax=5280.0,
            bag_addon_cad_3pax=270.0,
            hassle_penalty_cad=0.0,
        ),
    ]
    return [compute_effective_metrics(o, preferred_hub="BLR") for o in raw]


def load_history() -> List[dict]:
    if not HISTORY_FILE.exists():
        return []
    return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))


def save_outputs(best: RouteOption, ranked: List[RouteOption], verdict: str, reason: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()

    history = load_history()
    entry = {
        "timestamp_utc": now_iso,
        "best_option_id": best.option_id,
        "hub": best.hub,
        "structure": best.structure,
        "base_fare_cad_3pax": best.base_fare_cad_3pax,
        "effective_cost_cad": best.effective_cost_cad,
        "score": best.score,
        "verdict": verdict,
    }
    history.append(entry)
    HISTORY_FILE.write_text(json.dumps(history[-180:], indent=2), encoding="utf-8")

    agent_brief = (
        f"Target: YYZ <-> IXR | Dates: {best.depart_date} to {best.return_date} | "
        f"Pax: 2 Adults + 1 Child | Benchmark Hub: {best.hub} ({best.carriers}) | "
        f"Target All-In Benchmark: CA${best.effective_cost_cad:.0f} (beat this with VFR/NDC/single-PNR)"
    )

    payload = {
        "updated_at_utc": now_iso,
        "verdict": verdict,
        "reason": reason,
        "target_budget_cad_3pax": float(os.getenv("TARGET_BUDGET_CAD", "5400")),
        "recommended_option": asdict(best),
        "agent_handoff_brief": agent_brief,
        "all_ranked_options": [asdict(r) for r in ranked],
    }
    LATEST_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def decide_action(best: RouteOption, history: List[dict], target_budget: float) -> tuple[str, str]:
    recent_costs = [h["effective_cost_cad"] for h in history[-14:] if "effective_cost_cad" in h]
    median_14d = statistics.median(recent_costs) if recent_costs else best.effective_cost_cad

    if best.effective_cost_cad <= target_budget:
        return (
            "BUY",
            f"Effective 3-pax cost (CA${best.effective_cost_cad:.0f}) is at or below your CA${target_budget:.0f} target via {best.hub}."
        )
    if recent_costs and best.effective_cost_cad <= median_14d * 0.92:
        return (
            "BUY",
            f"Price dropped greater than 8% below the 14-day median (CA${median_14d:.0f} -> CA${best.effective_cost_cad:.0f})."
        )
    if best.effective_cost_cad <= target_budget * 1.08:
        return (
            "HOLD_AND_VERIFY_AGENT",
            f"Close to target (CA${best.effective_cost_cad:.0f} vs CA${target_budget:.0f}). Use the agent brief to test if private/VFR rates beat this."
        )
    return (
        "WAIT",
        f"Above target (CA${best.effective_cost_cad:.0f} vs CA${target_budget:.0f}) and near rolling baseline; keep monitoring."
    )


def main() -> None:
    target_budget = float(os.getenv("TARGET_BUDGET_CAD", "5400"))
    candidates = load_sample_candidates()
    ranked = sorted(candidates, key=lambda x: x.score)
    best = ranked[0]

    history = load_history()
    verdict, reason = decide_action(best, history, target_budget)
    save_outputs(best, ranked, verdict, reason)

    print(f"VERDICT: {verdict}")
    print(f"REASON : {reason}")
    print(f"PICK   : {best.option_id} | Base: CA${best.base_fare_cad_3pax:.0f} | Eff: CA${best.effective_cost_cad:.0f} | Score: {best.score:.0f}")
    print(f"BRIEF  : {json.loads(LATEST_FILE.read_text())['agent_handoff_brief']}")


if __name__ == "__main__":
    main()
