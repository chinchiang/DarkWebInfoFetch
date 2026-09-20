import copy
import unittest
from scripts import build_events as ev


def post(key, text="Acme By Actor", date="2026-09-19T00:00:00Z", handle="ransomlook", cves=None):
    return {"id": key, "handle": handle, "text": text, "url": "https://example.org/items/" + key,
            "created_at": date, "evidence_status": "unverified_claim", "countries": ["taiwan"],
            "source_item": {"source_item_id": handle + ":" + key},
            "enrichment": {"advisory": None, "cves": [{"cve": c, "kev": {"listed": False}} for c in cves or []]}}


def feed(*posts):
    return {"rules_version": "test", "posts": list(posts)}


def decision(events, action, **extra):
    return {"id": action, "reviewer": "PRIVATE_REVIEWER", "reason": "PRIVATE_SUPPLIER_NOTE", "at": "2026-09-20T00:00:00Z",
            "event_ids": [e["event_id"] for e in events], "expected_versions": {e["event_id"]: e["version"] for e in events}, "action": action, **extra}


class EventTests(unittest.TestCase):
    def test_duplicate_claims_are_not_independent_confirmation(self):
        f = feed(post("a"), post("b", handle="ransomwarelive"))
        result = ev.build(f)
        self.assertEqual(len(result["events"]), 2)
        self.assertEqual(len(result["candidates"]), 1)
        merged = ev.build(f, result, [decision(result["events"], "merge")])
        e = merged["events"][0]
        self.assertEqual(e["version"], 2)
        self.assertEqual(e["source_count"], 2)
        self.assertEqual(e["assessment"]["independent_confirmation_count"], 0)
        self.assertEqual(e["assessment"]["evidence_status"], "unverified_claim")
        ev.validate(merged, f)

    def test_different_months_and_cve_only(self):
        result = ev.build(feed(post("a"), post("b", date="2026-08-19T00:00:00Z")))
        self.assertEqual(result["candidates"], [])
        result = ev.build(feed(post("a", "Product A", cves=["CVE-2026-12345"]), post("b", "Other incident", cves=["CVE-2026-12345"])))
        self.assertEqual(result["candidates"][0]["recommendation"], "related_only")
        self.assertEqual(len(result["events"]), 2)

    def test_merge_split_idempotence_and_stale_version(self):
        f = feed(post("a"), post("b"))
        first = ev.build(f)
        d = decision(first["events"], "merge")
        merged = ev.build(f, first, [d])
        self.assertEqual(ev.build(f, merged, [d])["events"], merged["events"])
        with self.assertRaises(ValueError):
            ev.build(f, merged, [{**d, "reason": "edited"}])
        split = decision(merged["events"], "split", partitions=[["ransomlook:a"], ["ransomlook:b"]])
        self.assertEqual(len(ev.build(f, merged, [split])["events"]), 2)
        with self.assertRaises(ValueError):
            ev.build(f, merged, [{**split, "partitions": [["ransomlook:a"], ["ransomlook:a"]]}])
        with self.assertRaises(ValueError):
            ev.build(f, merged, [decision(first["events"], "merge", id="new")])

    def test_private_notes_and_scope(self):
        f = feed(post("a"))
        first = ev.build(f)
        d = decision(first["events"], "assess", evidence_refs=["ransomlook:a"], publish_assessment=True,
                     assessment={"priority": "track", "evidence_status": "confirmed", "confirmation_scope": {"source_item_id": "ransomlook:a", "excerpt": "Acme By Actor"}, "relevance": {"level": "unknown", "note": "SECRET_ASSET"}})
        result = ev.build(f, first, [d])
        self.assertNotIn("PRIVATE_REVIEWER", str(result))
        self.assertNotIn("PRIVATE_SUPPLIER_NOTE", str(result))
        self.assertNotIn("SECRET_ASSET", str(result))

    def test_review_invalidation_and_translation_stability(self):
        f = feed(post("a"))
        first = ev.build(f)
        d = decision(first["events"], "assess", evidence_refs=["ransomlook:a"], publish_assessment=True, assessment={"priority": "track"})
        reviewed = ev.build(f, first, [d])
        translated = copy.deepcopy(f)
        translated["posts"][0]["text_zh"] = "translation changed"
        same = ev.build(translated, reviewed)
        self.assertEqual(same["events"], reviewed["events"])
        translated["posts"][0]["text"] = "Different claim"
        changed = ev.build(translated, reviewed)
        self.assertEqual(changed["events"][0]["version"], 3)
        self.assertFalse(changed["events"][0]["assessment"]["human_override"])
        with self.assertRaises(ValueError):
            ev.build(translated, reviewed, [decision(reviewed["events"], "assess", id="stale", evidence_refs=["ransomlook:a"], publish_assessment=True, assessment={"priority":"track"})])

    def test_confirmation_and_immediate_gates(self):
        f = feed(post("a")); first = ev.build(f)
        for override in ({"evidence_status":"confirmed"}, {"priority":"immediate"}, {"evidence_status":"corroborated", "confirmation_scope":{"source_item_id":"ransomlook:a", "excerpt":"Acme"}, "independent_groups":[["ransomlook:a"]]}):
            with self.assertRaises(ValueError):
                ev.build(f, first, [decision(first["events"], "assess", publish_assessment=True, evidence_refs=["ransomlook:a"], assessment=override)])
        with self.assertRaises(ValueError):
            ev.build(f, first, [decision(first["events"], "assess", publish_assessment=False, evidence_refs=["ransomlook:a"], assessment={"priority":"track"})])

    def test_kev_without_assets_and_country_role(self):
        p = post("a", "Advisory", handle="twcertcc", cves=["CVE-2026-12345"])
        p["evidence_status"] = "needs_verification"
        p["enrichment"]["cves"][0]["kev"].update(listed=True, stale=False)
        event = ev.build(feed(p))["events"][0]
        self.assertEqual(event["assessment"]["urgency"]["level"], "asset_check")
        self.assertNotEqual(event["assessment"]["priority"], "immediate")
        self.assertEqual(event["country_roles"][0]["role"], "publisher_context")

    def test_pair_evaluation_and_stale_validation(self):
        f = feed(post("a"),post("b"),post("c", "Other")); result = ev.build(f)
        self.assertIsNone(result["evaluation"]["precision"])
        labels = [{"source_item_ids":pair,"same_event":True,"reviewer":"person","reason":"reviewed","at":"2026-09-20T00:00:00Z"} for pair in (["ransomlook:a","ransomlook:b"],["ransomlook:a","ransomlook:c"])]
        metrics = ev.evaluate(result, labels)
        self.assertEqual(metrics["precision"],1)
        self.assertEqual(metrics["recall"],0.5)
        with self.assertRaises(ValueError):
            ev.validate(result,feed(post("a")))

    def test_generic_urls_do_not_cluster(self):
        for url in ("https://example.org/", "https://example.org/group/actor", "https://example.org/pricing", "javascript:alert(1)"):
            self.assertIsNone(ev.canonical(url))

    def test_negation_and_withdrawal_do_not_escalate(self):
        for text in ("No outage was reported", "An outage. Nothing to do with cybersecurity."):
            p = post("a", text)
            p["evidence_status"] = "needs_verification"
            self.assertEqual(ev.build(feed(p))["events"][0]["assessment"]["priority"], "reference")
        p = post("a", "outage")
        p["evidence_status"] = "withdrawn"
        self.assertEqual(ev.build(feed(p))["events"][0]["assessment"]["priority"], "reference")


if __name__ == "__main__":
    unittest.main()
