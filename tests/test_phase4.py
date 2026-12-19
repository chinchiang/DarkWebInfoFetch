import concurrent.futures
import copy
import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from freshness_fixture import fresh_snapshot
from scripts.team_store import Store, TeamError, sha
from scripts.team_server import make_server, private_path, ROOT
from scripts.build_release import scan_public, build, PUBLIC_FILES
from datetime import datetime, timezone


EVENT = "evt-" + "a" * 24
FIXTURE = {"snapshot": "b" * 24, "fetched_at": "2026-09-20T00:00:00Z", "rows": [{"event_id": EVENT, "version": 1, "title": "Acme Corp reports a claim", "title_zh": "", "entities": ["Acme Corp"], "cves": [], "sources": ["test"], "published_at": datetime.now(timezone.utc).isoformat(), "source_item_ids": ["test:1"] , "evidence_status": "unverified_claim", "priority": "today_verify"}]}


class TeamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / "team.sqlite3")
        # Expensive password hashing is tested separately; fixture setup uses cached hashes.
        for name, role in (("admin", "admin"), ("alice", "analyst"), ("bob", "analyst"), ("reader", "viewer")):
            with patch("scripts.team_store.password_hash", return_value="fixture"):
                self.store.user(name, "not-a-real-password", role)

    def watch(self, user="alice", **extra):
        return self.store.save(user, "watches", None, 0, {"name": "PRIVATE_CANARY_SUPPLIER", "terms": ["Acme Corp"], "exclusions": [], "notes": "PRIVATE_CANARY_NOTE", "enabled": True, "owner": "alice", **extra})

    def test_roles_and_optimistic_concurrent_updates(self):
        with self.assertRaises(TeamError) as err:
            self.watch("reader")
        self.assertEqual(err.exception.status, 403)
        watch = self.watch()
        self.assertEqual(self.store.list("bob", "watches")[0]["notes"], "PRIVATE_CANARY_NOTE")
        def save(owner):
            try:
                self.store.save(owner, "watches", watch["id"], 1, {**watch, "owner": owner})
                return 200
            except TeamError as exc:
                return exc.status
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, ["alice", "bob"]))
        self.assertEqual(sorted(results), [200, 409])
        history = self.store.history("reader", "watches", watch["id"])
        self.assertEqual([item["revision"] for item in history], [1, 2])
        self.assertEqual(history[0]["notes"], "PRIVATE_CANARY_NOTE")
        with self.assertRaises(TeamError):
            self.store.save("alice", "cases", EVENT, 0, {"status": "closed", "event_version": 1, "owner": "reader"})
        with self.assertRaises(TeamError):
            self.store.audit_log("bob")
        self.assertTrue(self.store.audit_log("admin")["verified"])

    def test_dry_run_idempotence_and_material_version(self):
        watch = self.watch()
        first = self.store.dry_run("alice", FIXTURE)
        self.assertEqual(len(first), 1)
        self.assertFalse(first[0]["sent"])
        self.assertTrue(first[0]["why"])
        self.assertEqual(self.store.dry_run("bob", FIXTURE), [])
        translated = copy.deepcopy(FIXTURE)
        translated["rows"][0]["title_zh"] = "new translation"
        self.assertEqual(self.store.dry_run("bob", translated), [])
        # Watch edits do not resend the same event material version.
        self.store.save("alice", "watches", watch["id"], 1, {**watch, "notes": "updated"})
        self.assertEqual(self.store.dry_run("bob", translated), [])
        translated["rows"][0]["version"] = 2
        self.assertEqual(len(self.store.dry_run("alice", translated)), 1)
        self.assertEqual(len(self.store.deliveries("reader")), 2)
        with self.assertRaises(TeamError):
            self.store.dry_run("reader", FIXTURE)

    def test_concurrent_dry_run_and_watch_boundary(self):
        watch = self.watch()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda user: self.store.dry_run(user, FIXTURE), ["alice", "bob"]))
        self.assertEqual(sum(len(r) for r in results), 1)
        row = {**FIXTURE["rows"][0], "title": "NotAcme Corporation", "entities": []}
        self.assertEqual(self.store.match(row, watch), [])
        self.assertEqual(self.store.match(FIXTURE["rows"][0], {**watch, "exclusions": ["claim"]}), [])

    def test_double_blind_labels_and_frozen_adjudication(self):
        frozen = self.store.create_trial("admin", "trial-1", FIXTURE, "2026-09-19T00:00:00Z", 100)
        self.assertEqual(frozen["selected"], 1)
        self.assertNotIn("priority", frozen["events"][0])
        self.assertNotIn("evidence_status", frozen["events"][0])
        answer = {"relevant": True, "useful": True, "reason": "synthetic test only"}
        self.store.label("alice", "trial-1", EVENT, 0, answer)
        self.assertEqual(self.store.trial("bob", "trial-1")["own_labels"], [])
        self.assertEqual(self.store.report("admin", "trial-1")["labels"], [])
        with self.assertRaises(TeamError):
            self.store.adjudicate("admin", "trial-1", EVENT, answer)
        self.store.label("bob", "trial-1", EVENT, 0, {**answer, "relevant": False})
        with self.assertRaises(TeamError):
            self.store.label("alice", "trial-1", EVENT, 1, answer)
        report = self.store.report("admin", "trial-1")
        self.assertEqual(report["disagreements"], 1)
        self.assertFalse(report["two_week_window_elapsed"])
        self.assertIsNone(report["precision"])
        self.store.adjudicate("admin", "trial-1", EVENT, answer)
        with self.assertRaises(TeamError):
            self.store.adjudicate("admin", "trial-1", EVENT, answer)
        with self.assertRaises(TeamError):
            self.store.create_trial("admin", "trial-1", FIXTURE, "2026-09-19T00:00:00Z", 100)
        with self.assertRaises(TeamError):
            self.store.report("alice", "trial-1")

    def test_auth_hash_lockout_expiry_and_revocation(self):
        password = "a-real-test-only-passphrase"
        self.store.user("loginuser", password, "analyst")
        token, csrf = self.store.login("loginuser", password, "test-peer")
        self.assertEqual(self.store.session(token, csrf)["name"], "loginuser")
        with self.assertRaises(TeamError):
            self.store.session(token, "wrong")
        with self.store.connect() as db:
            row = dict(db.execute("SELECT * FROM users WHERE name='loginuser'").fetchone())
            self.assertNotEqual(row["password"], password)
            self.assertNotIn(token, str(db.execute("SELECT * FROM sessions").fetchall()))
            db.execute("UPDATE sessions SET expires=0 WHERE token=?", (sha(token),))
        with self.assertRaises(TeamError):
            self.store.session(token)
        token, _ = self.store.login("loginuser", password, "test-peer")
        self.store.user("loginuser", password, "viewer")
        with self.assertRaises(TeamError):
            self.store.session(token)
        for _ in range(5):
            with self.assertRaises(TeamError) as err:
                self.store.login("unknown", "wrong-password", "blocked-peer")
            self.assertEqual(err.exception.status, 401)
        with self.assertRaises(TeamError) as err:
            self.store.login("unknown", "wrong-password", "blocked-peer")
        self.assertEqual(err.exception.status, 429)

    def test_audit_tamper_backup_and_repository_path_rejected(self):
        self.watch()
        copy_path = Path(self.tmp.name) / "backup.sqlite3"
        self.store.backup(copy_path)
        restored = Store(copy_path)
        self.assertTrue(restored.audit_log("admin")["verified"])
        self.assertEqual(len(restored.list("alice", "watches")), 1)
        with self.store.connect() as db:
            db.execute("UPDATE audit SET payload_hash='tamper' WHERE seq=1")
        with self.assertRaises(TeamError):
            self.store.audit_log("admin")
        with self.assertRaises(ValueError):
            private_path(ROOT / ".local/team.sqlite3")

    def test_http_auth_origin_csrf_and_no_file_traversal(self):
        with patch("scripts.team_store.password_hash", return_value="fixture"):
            token, csrf = self.store.login("alice", "test-password", "http-peer")
            view_token, view_csrf = self.store.login("reader", "test-password", "http-peer")
        server = make_server(self.store, FIXTURE)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        origin = "http://127.0.0.1:" + str(server.server_port)
        def request(path, body=None, headers=None):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            base = {"Content-Type": "application/json", "Origin": origin}
            base.update(headers or {})
            conn.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, base)
            response = conn.getresponse()
            result = response.status, response.read(), dict(response.getheaders())
            conn.close()
            return result
        self.assertEqual(request("/api/watches")[0], 401)
        cookie = {"Cookie": "dwteam=" + token, "X-CSRF-Token": csrf}
        self.assertEqual(request("/api/me", headers=cookie)[0], 200)
        self.assertEqual(request("/api/dry-run", {}, {**cookie, "Origin": "http://evil.test"})[0], 403)
        self.assertEqual(request("/api/dry-run", {}, {**cookie, "X-CSRF-Token": ""})[0], 403)
        self.assertEqual(request("/api/dry-run", {}, {"Cookie": "dwteam=" + view_token, "X-CSRF-Token": view_csrf})[0], 403)
        self.assertEqual(request("/../team.sqlite3", headers=cookie)[0], 404)
        self.assertEqual(request("/api/me", headers={**cookie, "Host": "evil.test"})[0], 403)
        self.assertEqual(request("/api/cases", {"id": EVENT, "event_version": 999}, cookie)[0], 409)
        self.assertEqual(request("/api/logout", {}, cookie)[0], 200)
        self.assertEqual(request("/api/me", headers=cookie)[0], 401)
        self.assertEqual(request("/")[2]["Cache-Control"], "no-store")

    def test_public_release_rejects_private_fields_and_unlisted_assets(self):
        root = Path(self.tmp.name) / "public"
        for name in PUBLIC_FILES:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test", encoding="utf-8")
        (root / "assets").mkdir()
        (root / "assets/private.js").write_text("PRIVATE_CANARY_NOTE")
        (root / "private_app").mkdir()
        (root / "private_app/team.json").write_text("PRIVATE_CANARY_SUPPLIER")
        feed = {"parser_version": "p", "rules_version": "r", **fresh_snapshot(datetime.now(timezone.utc).isoformat()), "posts": [{"handle": "test"}]}
        (root / "data/feed.json").write_text(json.dumps(feed))
        release = build(root, validate=False)
        self.assertFalse((release / "assets/private.js").exists())
        self.assertFalse((release / "private_app").exists())
        self.assertFalse(any(b"PRIVATE_CANARY" in p.read_bytes() for p in release.rglob("*") if p.is_file()))
        feed["posts"][0]["notes"] = "PRIVATE_CANARY_NOTE"
        (root / "data/feed.json").write_text(json.dumps(feed))
        with self.assertRaisesRegex(ValueError, "Private collaboration"):
            build(root, validate=False)


if __name__ == "__main__":
    unittest.main()
