"""Offline M-05 fail-closed report tests (no market/network calls)."""
import copy
import unittest

from tools.m04_contract import build_conservative_plan
from tools.m05_synthesis import build_report


def fixture():
    return {
        "asset": "SYN-USDT", "market": "SPOT", "as_of": "2026-12-19T15:00:00Z",
        "identity_status": "AMBIGUOUS_TOKEN_IDENTITY", "interval": "1h",
        "max_age_seconds": 14400,
        "coverage": {
            "registered": ["kucoin", "coinbase"],
            "selected": ["kucoin", "coinbase"],
            "attempted": ["kucoin", "coinbase"],
            "successful": ["kucoin"],
            "used_for_comparison": ["kucoin"],
            "failed": ["coinbase"],
            "excluded": [],
        },
        "source_outcomes": [
            {"source_id": "kucoin", "status": "OK", "reason": None},
            {"source_id": "coinbase", "status": "ERROR", "reason": "TIMEOUT"},
        ],
        "observations": [
            {"id": "window", "domain": "technical", "source_id": "kucoin",
             "status": "OK", "observed_at": "2026-12-19T14:00:00Z",
             "closed": True, "candles_count": 64},
        ],
    }


class M05OfflineReportTests(unittest.TestCase):
    def test_candidate_evidence_is_not_completed_analysis(self):
        request = fixture()
        report = build_report(request, build_conservative_plan(request), reference_venue="kucoin")
        self.assertEqual(report["scenario_status"], "NO_SIGNAL")
        self.assertEqual(report["evidence_refs"], [{"domain": "technical", "observation_id": "window"}])
        self.assertEqual(report["source_coverage"]["failed"], ["coinbase"])
        self.assertEqual(len(report["domain_assessments"]), 8)
        self.assertTrue(all(x["status"] == "NOT_EXECUTED" for x in report["domain_assessments"]))
        self.assertIn("CANONICAL_IDENTITY_NOT_VERIFIED", report["missing_data"])
        self.assertIsNone(report["entry_condition"])
        self.assertIsNone(report["targets"])

    def test_unavailable_reference_venue_is_not_misrepresented(self):
        request = fixture()
        result = build_report(request, build_conservative_plan(request), reference_venue="coinbase")
        self.assertIn("REFERENCE_VENUE_UNAVAILABLE", result["missing_data"])
        self.assertEqual(result["scenario_status"], "NO_SIGNAL")

    def test_unknown_reference_venue_rejected(self):
        request = fixture()
        with self.assertRaisesRegex(ValueError, "UNKNOWN_REFERENCE_VENUE"):
            build_report(request, build_conservative_plan(request), reference_venue="unknown")

    def test_forged_m04_identity_rejected(self):
        request = fixture()
        plan = build_conservative_plan(request)
        plan["identity_approved"] = True
        with self.assertRaisesRegex(ValueError, "INDEPENDENT_IDENTITY_NOT_PROVEN"):
            build_report(request, plan)

    def test_injected_trade_signal_rejected(self):
        request = fixture()
        plan = build_conservative_plan(request)
        plan["signal_status"] = "BUY"
        with self.assertRaisesRegex(ValueError, "M05_SIGNAL_NOT_AUTHORIZED"):
            build_report(request, plan)

    def test_unexecuted_source_claim_rejected(self):
        request = fixture()
        plan = build_conservative_plan(request)
        plan["analysis_used_sources"] = ["kucoin"]
        with self.assertRaisesRegex(ValueError, "UNEXECUTED_ANALYSIS_CLAIMED"):
            build_report(request, plan)

    def test_stale_evidence_rejected(self):
        request = fixture()
        plan = build_conservative_plan(request)
        request["observations"][0]["observed_at"] = "2026-12-19T09:00:00Z"
        with self.assertRaisesRegex(ValueError, "EVIDENCE_STALE"):
            build_report(request, plan)


if __name__ == "__main__":
    unittest.main()
