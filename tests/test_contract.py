import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("live_search", Path("api/live-search.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_two_leg_join_and_scoring():
    intl_mock = [{
        "price": 4500.0,
        "flights": [{
            "airline": "Air Canada",
            "arrival_airport": {"time": "2027-03-11 04:00"},
        }],
    }]
    dom_mock = [{
        "price": 50000.0,  # INR
        "flights": [{
            "airline": "IndiGo",
            "departure_airport": {"time": "2027-03-11 07:00"},  # 3.0h buffer -> WARN_BUFFER
        }],
    }]

    res = mod.join_and_score_itineraries(intl_mock, dom_mock, "BLR", pax_count=3, inr_to_cad=0.0156)
    assert len(res) == 1
    top = res[0]
    assert top["intl_fare_cad"] == 4500.0
    assert top["dom_fare_cad"] == 780.0
    assert top["bag_addon_cad_3pax"] == 165.0
    assert top["outbound_buffer_hrs"] == 3.0
    assert top["risk_penalty_cad"] == 140.0
    assert top["gatekeeper_status"] == "WARN_BUFFER"
    assert top["effective_cost_cad"] == 5445.0
    assert top["score"] == 5585.0


def test_ai_pick_rule_engine():
    sample = [{
        "option_id": "BLR-I1D1",
        "carriers": "Air Canada + IndiGo",
        "effective_cost_cad": 5445.0,
        "score": 5585.0,
        "outbound_buffer_hrs": 3.0,
        "return_buffer_hrs": 5.0,
    }]
    pick = mod.generate_ai_pick(sample, "BLR", "2027-03-10", "2027-03-24", 3)
    assert pick["option_id"] == "BLR-I1D1"
    assert "reason" in pick and len(pick["reason"]) > 10


if __name__ == "__main__":
    test_two_leg_join_and_scoring()
    test_ai_pick_rule_engine()
    print("ALL CONTRACT TESTS PASSED")
