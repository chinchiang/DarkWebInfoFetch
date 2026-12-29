"""The feed fetcher must not be steered at the runner's own network.

A mirror chooses both the document it serves and where it redirects, and the
GitHub Actions runner has loopback, private ranges and a cloud metadata
service within reach. Every URL the fetcher opens, and every redirect hop,
goes through check_destination(); this is where that contract is pinned.
"""
import contextlib
import http.server
import socket
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch_feed as feed


def resolving_to(mapping):
    """A getaddrinfo stand-in: name -> list of addresses, or NameError-ish."""
    def fake(host, port, *args, **kwargs):
        if host not in mapping:
            raise socket.gaierror(-2, "Name or service not known")
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 0)) for a in mapping[host]]
    return fake


class DestinationTests(unittest.TestCase):
    def test_literal_internal_addresses_are_refused(self):
        for url in ("http://127.0.0.1/", "http://[::1]/", "http://10.1.2.3/feed", "http://172.16.5.5/",
                    "http://192.168.1.1/rss", "http://169.254.169.254/latest/meta-data/", "http://[fd00:ec2::254]/",
                    "http://0.0.0.0/", "http://224.0.0.1/", "http://localhost/rss", "http://LOCALHOST:8080/"):
            with self.subTest(url=url), self.assertRaises(feed.BlockedDestination):
                feed.check_destination(url)

    def test_wrong_scheme_and_credentials_are_refused(self):
        for url in ("ftp://example.com/feed", "file:///etc/passwd", "gopher://example.com/", "http://user:pw@example.com/"):
            with self.subTest(url=url), self.assertRaises(feed.BlockedDestination):
                feed.check_destination(url)

    def test_names_are_resolved_not_just_literals(self):
        table = {"metadata.google.internal": ["169.254.169.254"], "public.example": ["93.184.216.34"],
                 "dual.example": ["93.184.216.34", "10.0.0.5"], "v6.example": ["2606:2800:220:1:248:1893:25c8:1946"]}
        with patch.object(feed.socket, "getaddrinfo", resolving_to(table)):
            with self.assertRaises(feed.BlockedDestination):
                feed.check_destination("https://metadata.google.internal/computeMetadata/v1/")
            with self.assertRaises(feed.BlockedDestination):
                feed.check_destination("https://dual.example/rss")  # one private answer is enough to refuse
            with self.assertRaises(feed.BlockedDestination):
                feed.check_destination("https://does-not-resolve.example/rss")
            self.assertEqual(feed.check_destination("https://public.example/rss"), "https://public.example/rss")
            self.assertEqual(feed.check_destination("https://v6.example/rss"), "https://v6.example/rss")

    def test_blocked_destination_is_a_urlerror(self):
        """Every except-clause around a fetch already lists URLError, so a
        refused destination reads as one more dead mirror, not a crash."""
        self.assertTrue(issubclass(feed.BlockedDestination, urllib.error.URLError))


class RedirectTests(unittest.TestCase):
    """An end-to-end hop: the first host is allowed, the redirect target is
    not, and the target is never requested."""

    @classmethod
    def setUpClass(cls):
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                if self.path == "/moved":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{cls.port}/secret")
                    self.end_headers()
                elif self.path == "/moved-public":
                    self.send_response(302)
                    self.send_header("Location", f"http://mirror.test:{cls.port}/feed")
                    self.end_headers()
                else:
                    body = b"<rss><channel><title>ok</title></channel></rss>"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            def log_message(self, *args):
                pass

        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.hits = hits
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def allow_only(self, *hosts):
        """Pretend `hosts` are public and everything else is not, while the
        socket still connects to the local test server.

        Two patches, because there are two checks: the name-level one before
        a request, and the address-level one when the socket is opened. The
        second is what stops DNS rebinding, and it would rightly refuse the
        loopback address these names are made to resolve to."""
        stack = contextlib.ExitStack()
        stack.enter_context(patch.object(feed, "public_address", lambda host: host in hosts))
        stack.enter_context(patch.object(feed, "_routable", lambda address: True))
        return stack

    def test_redirect_into_the_runner_is_refused_before_it_is_fetched(self):
        self.hits.clear()
        with self.allow_only("mirror.test"), patch.object(socket, "getaddrinfo",
                                                          lambda host, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", self.port))]):
            with self.assertRaises(feed.BlockedDestination):
                feed.http_get(f"http://mirror.test:{self.port}/moved")
        self.assertEqual(self.hits, ["/moved"], "the redirect target must never be requested")

    def test_redirect_to_a_public_host_is_followed(self):
        self.hits.clear()
        with self.allow_only("mirror.test"), patch.object(socket, "getaddrinfo",
                                                          lambda host, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", self.port))]):
            status, body = feed.http_get(f"http://mirror.test:{self.port}/moved-public")
        self.assertEqual(status, 200)
        self.assertIn(b"<rss>", body)
        self.assertEqual(self.hits, ["/moved-public", "/feed"])

    def test_the_initial_url_is_checked_too(self):
        with self.assertRaises(feed.BlockedDestination):
            feed.http_get(f"http://127.0.0.1:{self.port}/feed")


if __name__ == "__main__":
    unittest.main()
