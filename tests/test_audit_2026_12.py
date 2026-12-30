"""Regressions for the defects confirmed in the 2026-12-29 review."""
import json
import os
import stat
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import apply_takedown  # noqa: E402
import fetch_feed as feed  # noqa: E402
from team_store import Store  # noqa: E402

FEED = json.loads((Path(__file__).resolve().parents[1] / "data" / "feed.json").read_text(encoding="utf-8"))


class TakedownKeyTests(unittest.TestCase):
    def test_every_published_post_can_be_named_in_a_takedown(self):
        """232 of 770 keys were refused: every site-feed id is a URL."""
        refused = [feed.post_key(p) for p in FEED["posts"]
                   if not feed.POST_KEY_RX.fullmatch(feed.post_key(p).lower())]
        self.assertEqual(refused, [])

    def test_a_url_shaped_key_is_applied(self):
        post = {"handle": "databreaches", "id": "https://databreaches.net/?p=131598", "text": "t"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(feed, "TAKEDOWN_FILE", Path(tmp) / "list.json"), \
                patch.object(feed, "load_existing", return_value={"posts": [post]}):
            feed.TAKEDOWN_FILE.write_text('{"schema_version":1,"takedowns":[]}')
            apply_takedown.register(feed.post_key(post), "copyright")
            self.assertTrue(feed.taken_down(post, feed.load_takedowns()))

    def test_keys_still_cannot_carry_an_address_or_free_text(self):
        entry = {"reason": "privacy", "requested_at": "2026-12-29"}
        for key in ("campuscodi:person@example.org", "campuscodi:please remove this",
                    "campuscodi:", "no-separator", "x:" + "a" * 401):
            with self.subTest(key=key):
                self.assertTrue(feed.validate_takedowns(
                    {"schema_version": 1, "takedowns": [entry | {"post_key": key}]}))


class DestinationTests(unittest.TestCase):
    def test_routable_looking_internal_ranges_are_refused(self):
        for host in ("100.64.0.1", "100.100.100.200", "168.63.129.16", "192.88.99.1",
                     "::ffff:168.63.129.16", "::ffff:100.64.0.1"):
            with self.subTest(host=host):
                self.assertFalse(feed.public_address(host))

    def test_ordinary_public_addresses_still_pass(self):
        for host in ("93.184.216.34", "1.1.1.1", "2606:4700:4700::1111"):
            with self.subTest(host=host):
                self.assertTrue(feed.public_address(host))

    def test_https_is_not_followed_down_to_http(self):
        handler = feed.SafeRedirectHandler()
        request = urllib.request.Request("https://feed.example/rss")
        with patch.object(feed, "public_address", return_value=True):
            with self.assertRaises(feed.BlockedDestination):
                handler.redirect_request(request, None, 302, "Found", {}, "http://feed.example/rss")
            self.assertIsNotNone(
                handler.redirect_request(request, None, 302, "Found", {}, "https://www.feed.example/rss"))


class ParserTests(unittest.TestCase):
    ITEM = (b"<rss><channel><item><title>ransomware victim database leaked</title>"
            b"<link>%s</link><pubDate>Tue, 29 Dec 2026 00:00:00 +0000</pubDate></item></channel></rss>")

    def test_doctype_behind_padding_is_refused(self):
        bomb = (b'<?xml version="1.0"?>' + b" " * 5000 + b'<!DOCTYPE r [<!ENTITY a "aaaa">]>'
                b"<rss><channel><item><title>&a;</title><link>https://x.example/</link></item></channel></rss>")
        with self.assertRaises(feed.UpstreamRejected):
            feed.parse_xml(bomb)

    def test_doctype_quoted_in_cdata_is_not_a_declaration(self):
        body = (b"<rss><channel><item><title><![CDATA[" + b"x" * 10 + b" <!DOCTYPE html> leak]]></title>"
                b"<link>https://x.example/1</link></item></channel></rss>")
        self.assertIn("<!DOCTYPE html>", feed.parse_xml(body).findtext(".//title"))

    def test_item_with_a_non_web_link_is_dropped_not_published(self):
        for link in (b"httpx://evil.example/a", b"http:evil", b"javascript:alert(1)", b"https://"):
            with self.subTest(link=link):
                self.assertEqual(feed.parse_feed(self.ITEM % link, "therecord"), [])
        self.assertEqual(len(feed.parse_feed(self.ITEM % b"https://therecord.media/a", "therecord")), 1)


@unittest.skipIf(os.name == "nt", "POSIX file modes")
class PrivateStoreTests(unittest.TestCase):
    def mode(self, path):
        return stat.S_IMODE(os.stat(path).st_mode)

    def test_database_and_backup_are_owner_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.umask(0o022)
            try:
                path = Path(tmp) / "new" / "team.sqlite3"
                store = Store(path)
                backup = Path(tmp) / "backups" / "copy.sqlite3"
                store.backup(backup)
            finally:
                os.umask(previous)
            self.assertEqual(self.mode(path), 0o600)
            self.assertEqual(self.mode(path.parent), 0o700)
            self.assertEqual(self.mode(backup), 0o600)

    def test_an_existing_loose_database_is_tightened(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "team.sqlite3"
            Store(path)
            os.chmod(path, 0o644)
            Store(path)
            self.assertEqual(self.mode(path), 0o600)


class FetchWorkflowBoundaryTests(unittest.TestCase):
    """The job that parses untrusted feeds and the job that can push are
    different jobs. Steps of one job share a workspace, so a token withheld
    from a step's environment was still within reach of a planted git hook."""

    TEXT = (Path(__file__).resolve().parents[1] / ".github/workflows/fetch.yml").read_text(encoding="utf-8")

    def job(self, name):
        import re
        match = re.search(rf"^  {name}:\n(.*?)(?=^  \w[\w-]*:\n|\Z)", self.TEXT, re.M | re.S)
        self.assertIsNotNone(match, f"no {name} job")
        return "\n".join(line for line in match.group(1).splitlines()
                         if not line.lstrip().startswith("#"))

    def test_workflow_default_is_read_only(self):
        head = self.TEXT[:self.TEXT.index("\njobs:")]
        self.assertIn("permissions:\n  contents: read\n", head)
        self.assertNotIn(": write", head)

    def test_fetch_job_cannot_write_and_never_sees_the_token(self):
        fetch = self.job("fetch")
        self.assertIn("permissions:\n      contents: read\n", fetch)
        self.assertNotIn("write", fetch)
        self.assertNotIn("GITHUB_TOKEN", fetch)
        self.assertIn("scripts/fetch_feed.py", fetch)
        self.assertIn("actions/upload-artifact@", fetch)

    def test_commit_job_runs_nothing_from_the_repository_or_the_artifact(self):
        commit = self.job("commit")
        self.assertIn("needs: fetch", commit)
        self.assertIn("contents: write", commit)
        self.assertNotIn("issues: write", commit)
        self.assertIn("persist-credentials: false", commit)
        import re
        self.assertIsNone(re.search(r"\b(?:python3?|node|bash|sh|source)\s|scripts/|\./", commit))
        self.assertNotIn("setup-", commit)

    def test_notify_job_cannot_push(self):
        notify = self.job("notify")
        self.assertIn("issues: write", notify)
        self.assertIn("contents: read", notify)
        self.assertNotIn("contents: write", notify)

    def test_the_uploaded_paths_are_the_committed_paths(self):
        import re
        uploaded = set(re.search(r"path: \|\n((?:\s+\S+\n)+)", self.job("fetch")).group(1).split())
        added = set(re.search(r"git add (.+)", self.job("commit")).group(1).split())
        self.assertEqual(uploaded, added)


class WriterWorkflowBoundaryTests(unittest.TestCase):
    """Every workflow that pushes follows the fetch.yml shape: the jobs that
    run repository code are read-only, and the one job holding contents: write
    copies named files from an artifact and runs nothing."""

    WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    # workflow -> (jobs that run code, the job that pushes)
    LAYOUT = {"fetch.yml": (("fetch",), "commit"),
              "evaluate.yml": (("sample",), "commit"),
              "publish.yml": (("build", "record"), "record-commit")}

    def jobs(self, name):
        import re
        text = (self.WORKFLOWS / name).read_text(encoding="utf-8")
        body = text[text.index("\njobs:"):]
        found = {}
        for match in re.finditer(r"^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)", body, re.M | re.S):
            found[match.group(1)] = "\n".join(
                line for line in match.group(2).splitlines() if not line.lstrip().startswith("#"))
        return text, found

    def test_only_the_commit_job_can_write_contents(self):
        for name, (_, pusher) in self.LAYOUT.items():
            text, jobs = self.jobs(name)
            with self.subTest(workflow=name):
                self.assertNotIn(": write", text[:text.index("\njobs:")])
                writers = [job for job, body in jobs.items() if "contents: write" in body]
                self.assertEqual(writers, [pusher])

    def test_jobs_that_run_repository_code_hold_no_token(self):
        for name, (runners, _) in self.LAYOUT.items():
            _, jobs = self.jobs(name)
            for job in runners:
                with self.subTest(workflow=name, job=job):
                    self.assertIn("scripts/", jobs[job])
                    self.assertNotIn("GITHUB_TOKEN", jobs[job])
                    self.assertNotIn("contents: write", jobs[job])
                    self.assertNotIn("issues: write", jobs[job])

    def test_the_commit_job_executes_nothing(self):
        import re
        for name, (_, pusher) in self.LAYOUT.items():
            _, jobs = self.jobs(name)
            body = jobs[pusher]
            with self.subTest(workflow=name):
                self.assertIn("persist-credentials: false", body)
                self.assertIn("actions/download-artifact@", body)
                self.assertIn("git push", body)
                self.assertNotIn("setup-", body)
                self.assertIsNone(re.search(r"\b(?:python3?|node|bash|sh|source)\s|scripts/|\./", body))
                # Values from other jobs reach the script through env only.
                for block in re.findall(r"run: \|\n((?:\s{10,}.*\n?)+)", body):
                    self.assertNotIn("${{", block)


class StaticAnalysisTests(unittest.TestCase):
    WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"

    def test_no_checkout_keeps_its_credentials(self):
        """The first zizmor run found three checkouts that left the token in
        .git/config. None needs it: the jobs that push set their own header."""
        import re
        seen = 0
        for workflow in sorted(self.WORKFLOWS.glob("*.yml")):
            steps = re.split(r"\n\s+- ", workflow.read_text(encoding="utf-8"))
            for step in steps:
                if step.startswith("uses: actions/checkout@"):
                    seen += 1
                    with self.subTest(workflow=workflow.name):
                        self.assertIn("persist-credentials: false", step)
        self.assertGreaterEqual(seen, 10)

    def test_the_analysis_workflow_scans_code_and_workflows(self):
        text = (self.WORKFLOWS / "analysis.yml").read_text(encoding="utf-8")
        self.assertIn("language: [actions, javascript-typescript, python]", text)
        self.assertIn("github/codeql-action/analyze@", text)
        self.assertIn("zizmorcore/zizmor-action@", text)
        # zizmor must fail the job, not only file a report.
        self.assertIn("advanced-security: false", text)
        self.assertIn("pull_request:", text)
        self.assertEqual(text.count("security-events: write"), 1)


class ConnectTimeDestinationTests(unittest.TestCase):
    """DNS rebinding: a name that answers with a public address when it is
    checked and a private one when it is connected to."""

    PUBLIC = "93.184.216.34"

    def setUp(self):
        import http.server
        import threading
        hits = self.hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.headers.get("Host"))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args):
                pass

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        # No proxy: the socket must go straight to what the name resolved to.
        self.opener = feed.build_opener(proxies={})

    def answers(self, *addresses):
        """getaddrinfo that gives one canned answer per call, in order."""
        import socket
        queue = list(addresses)

        def fake(host, port, *args, **kwargs):
            address = queue.pop(0) if len(queue) > 1 else queue[0]
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port or 0))]
        return fake

    def get(self):
        with patch.object(feed, "OPENER", self.opener):
            return feed.http_get(f"http://feed.example:{self.port}/rss")

    def test_a_name_that_turns_private_after_the_check_is_not_connected_to(self):
        import socket
        with patch.object(socket, "getaddrinfo", self.answers(self.PUBLIC, "127.0.0.1")):
            with self.assertRaises(feed.BlockedDestination) as caught:
                self.get()
        self.assertIn("connect time", str(caught.exception))
        self.assertEqual(self.hits, [], "the local service was reached")

    def test_one_private_answer_among_public_ones_refuses_the_name(self):
        import socket

        def mixed(host, port, *args, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port or 0))
                    for address in (self.PUBLIC, "169.254.169.254")]
        with patch.object(socket, "getaddrinfo", mixed), self.assertRaises(feed.BlockedDestination):
            feed.connect_checked(("feed.example", 80))

    def test_the_socket_goes_to_the_address_that_was_vetted(self):
        """The positive path, so the test above cannot pass merely because
        nothing connects: with the loopback address declared routable for the
        test, the request arrives at it carrying the feed's Host header."""
        import socket
        with patch.object(socket, "getaddrinfo", self.answers("127.0.0.1")), \
             patch.object(feed, "_routable", return_value=True):
            status, body = self.get()
        self.assertEqual((status, body), (200, b"ok"))
        self.assertEqual(self.hits, [f"feed.example:{self.port}"])

    def test_every_request_the_fetcher_makes_uses_the_checked_connection(self):
        import inspect
        import http.client
        names = {type(handler).__name__ for handler in feed.OPENER.handlers}
        self.assertLessEqual({"CheckedHTTPHandler", "CheckedHTTPSHandler", "SafeRedirectHandler"}, names)
        self.assertNotIn("HTTPHandler", names)
        self.assertNotIn("HTTPSHandler", names)
        for connection in (feed.CheckedHTTPConnection("feed.example"), feed.CheckedHTTPSConnection("feed.example")):
            self.assertIs(connection._create_connection, feed.connect_checked)
        # The hook this relies on is private to http.client; fail here, loudly,
        # if a Python release stops calling it.
        self.assertIn("self._create_connection(", inspect.getsource(http.client.HTTPConnection.connect))
        self.assertNotIn("urlopen(", (Path(feed.__file__)).read_text(encoding="utf-8"))


class EnrichmentDestinationTests(unittest.TestCase):
    """The enrichment requests go to three fixed names. Which addresses those
    names answer with is checked where the socket is opened, as for feeds."""

    def setUp(self):
        from scripts import enrich_feed
        self.enrichment = enrich_feed

    def resolving_to(self, address):
        import socket

        def fake(host, port, *args, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port or 0))]
        return fake

    def test_the_opener_uses_the_checked_connections(self):
        kinds = {type(handler) for handler in self.enrichment.OPENER.handlers}
        self.assertIn(self.enrichment.rules.CheckedHTTPSHandler, kinds)
        self.assertIn(self.enrichment.rules.CheckedHTTPHandler, kinds)
        self.assertIn(self.enrichment.NoRedirect, kinds)
        self.assertNotIn(urllib.request.HTTPSHandler, kinds)
        self.assertNotIn(urllib.request.HTTPRedirectHandler, kinds)

    def test_an_allowlisted_name_answering_with_a_private_address_is_refused(self):
        import socket
        for address in ("10.0.0.5", "127.0.0.1", "169.254.169.254"):
            with self.subTest(address=address), \
                 patch.object(self.enrichment, "OPENER", self.enrichment.build_opener(proxies={})), \
                 patch.object(socket, "getaddrinfo", self.resolving_to(address)), \
                 patch.object(socket.socket, "connect") as connect:
                # The enrichment module's own copy of the class: the test imports
                # the fetcher under a second name.
                with self.assertRaises(self.enrichment.rules.BlockedDestination):
                    self.enrichment.get(self.enrichment.KEV_URL)
                connect.assert_not_called()

    def test_a_refusal_leaves_the_cached_value_in_place(self):
        """BlockedDestination is an OSError, which refresh_record already
        turns into stale_cache instead of failing the run."""
        import socket
        from datetime import datetime, timezone
        old = {"value": {"entries": {}}, "checked_at": "2026-12-01T00:00:00Z", "status": "ok"}
        with patch.object(self.enrichment, "OPENER", self.enrichment.build_opener(proxies={})), \
             patch.object(socket, "getaddrinfo", self.resolving_to("10.0.0.5")):
            record = self.enrichment.refresh_record(
                old, lambda: self.enrichment.parse_kev(self.enrichment.get(self.enrichment.KEV_URL)),
                datetime(2026, 12, 29, tzinfo=timezone.utc))
        self.assertEqual(record["status"], "stale_cache")
        self.assertEqual(record["value"], old["value"])
        self.assertIn("BlockedDestination", record["error"])


class EveryPageDeclaresTheIconTests(unittest.TestCase):
    """PageResourceTests covers the four pages that existed when it was
    written. events.html was added later without the line, and asked for
    /favicon.ico on every first load -- the omission that test was for."""

    def test_all_public_pages_point_at_the_same_icon_file(self):
        root = Path(__file__).resolve().parents[1]
        pages = sorted(path.name for path in root.glob("*.html"))
        self.assertGreaterEqual(len(pages), 6)
        for page in pages:
            with self.subTest(page=page):
                self.assertIn('<link rel="icon" href="assets/favicon.svg">',
                              (root / page).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
