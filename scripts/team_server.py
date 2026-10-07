"""Loopback-only private workbench. No outbound notifications or public file serving."""
import argparse
import getpass
import json
import os
import re
import sqlite3
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

if __package__:
    from .team_store import Store, TeamError, ROLES
    from .build_reader import validate as validate_reader
else:
    from team_store import Store, TeamError, ROLES
    from build_reader import validate as validate_reader

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "private_app"
MAX_BODY = 65536


def private_path(path):
    value = Path(path).expanduser().resolve()
    if value.is_relative_to(ROOT):
        raise ValueError("Private database and backups must be outside the public repository")
    return value


def default_db():
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) / "DarkWatch" / "team.sqlite3"


def load_index(root=ROOT):
    feed = json.loads((root / "data/feed.json").read_text(encoding="utf-8"))
    events = json.loads((root / "data/events.json").read_text(encoding="utf-8"))
    validate_reader(root, feed, events)
    return json.loads((root / "data/reader/index.json").read_text(encoding="utf-8"))


def make_server(store, index, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log credentials, queries, notes or request bodies.

        def setup(self):
            super().setup()
            self.connection.settimeout(15)

        def reply(self, status, value, mime="application/json; charset=utf-8", cookie=None):
            body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Darkwatch-Schema", "1")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def token(self):
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
            except CookieError:
                return ""  # a malformed header is "not signed in" (401), not a 500
            return cookie["dwteam"].value if "dwteam" in cookie else ""

        def dispatch(self, mutation=False):
            try:
                address = "127.0.0.1:" + str(self.server.server_port)
                if self.headers.get("Host") != address:
                    raise TeamError(403, "Use the exact loopback address")
                if mutation and self.headers.get("Origin") != "http://" + address:
                    raise TeamError(403, "Same-origin requests required")
                if self.headers.get("Sec-Fetch-Site") == "cross-site":
                    raise TeamError(403, "Cross-site requests rejected")
                path = urlsplit(self.path).path
                query = parse_qs(urlsplit(self.path).query)
                if not mutation and path in {"/", "/app.js", "/style.css"}:
                    file, mime = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8")}[path]
                    self.reply(200, (UI / file).read_bytes(), mime)
                    return
                body = {}
                if mutation:
                    if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
                        raise TeamError(415, "JSON requests required")
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= MAX_BODY:
                        raise TeamError(413, "Request too large or empty")
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise TeamError(400, "JSON object required")
                if mutation and path == "/api/login":
                    token, csrf = store.login(body.get("username"), body.get("password"), self.client_address[0])
                    self.reply(200, {"csrf": csrf}, cookie="dwteam=" + token + "; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800")
                    return
                principal = store.session(self.token(), self.headers.get("X-CSRF-Token", "") if mutation else None)
                user = principal["name"]
                if path == "/api/me" and not mutation:
                    result = principal
                elif path == "/api/logout" and mutation:
                    store.logout(self.token())
                    self.reply(200, {"logged_out": True}, cookie="dwteam=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
                    return
                elif path == "/api/events" and not mutation:
                    result = {"snapshot": index["snapshot"], "fetched_at": index["fetched_at"], "rows": index["rows"]}
                elif path == "/api/users" and not mutation:
                    with store.connect() as db:
                        result = [dict(r) for r in db.execute("SELECT name,role FROM users WHERE active=1 ORDER BY name")]
                elif path == "/api/history" and not mutation:
                    result = store.history(user, query.get("collection", [""])[0], query.get("id", [""])[0])
                elif path in {"/api/watches", "/api/cases"}:
                    table = path.rsplit("/", 1)[-1]
                    if mutation:
                        if table == "cases":
                            event = next((r for r in index["rows"] if r["event_id"] == body.get("id")), None)
                            if not event or body.get("event_version") != event["version"]:
                                raise TeamError(409, "Event version changed or is unavailable; reload")
                        result = store.save(user, table, body.get("id"), body.get("expected_revision"), body)
                    else:
                        result = store.list(user, table)
                elif path == "/api/replay" and mutation:
                    watches = store.list(user, "watches")
                    watch = next((w for w in watches if w["id"] == body.get("watch_id")), None)
                    if not watch:
                        raise TeamError(404, "Save the watch before replay")
                    result = [{"event": row, "why": matches} for row in index["rows"] if (matches := store.match(row, watch))]
                elif path == "/api/dry-run" and mutation:
                    result = {"sent": False, "new_records": store.dry_run(user, index)}
                elif path == "/api/deliveries" and not mutation:
                    result = store.deliveries(user)
                elif path == "/api/trials" and mutation:
                    result = store.create_trial(user, body.get("id"), index, body.get("cutoff"), body.get("count", 100))
                elif path == "/api/trial" and not mutation:
                    result = store.trial(user, query.get("id", [""])[0])
                elif path == "/api/labels" and mutation:
                    result = store.label(user, body.get("trial_id"), body.get("event_id"), body.get("expected_revision"), body)
                elif path == "/api/adjudicate" and mutation:
                    result = store.adjudicate(user, body.get("trial_id"), body.get("event_id"), body)
                elif path == "/api/report" and not mutation:
                    result = store.report(user, query.get("id", [""])[0])
                elif path == "/api/audit" and not mutation:
                    result = store.audit_log(user)
                else:
                    raise TeamError(404, "Not found")
                self.reply(200, result)
            except TeamError as exc:
                self.reply(exc.status, {"error": exc.message})
            except (ValueError, TypeError, KeyError, AttributeError):
                self.reply(400, {"error": "Invalid request"})
            except sqlite3.OperationalError:
                self.reply(503, {"error": "Database busy or unavailable; retry without overwriting"})
            except Exception:
                self.reply(500, {"error": "Internal error; no changes confirmed"})

        def do_GET(self):
            self.dispatch()

        def do_POST(self):
            self.dispatch(True)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=default_db())
    commands = parser.add_subparsers(dest="command", required=True)
    user = commands.add_parser("user", help="Create/rotate an account using a hidden password prompt")
    user.add_argument("name")
    user.add_argument("--role", choices=sorted(ROLES), required=True)
    user.add_argument("--disable", action="store_true")
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8788)
    backup = commands.add_parser("backup")
    backup.add_argument("destination", type=Path)
    args = parser.parse_args()
    store = Store(private_path(args.db))
    if args.command == "user":
        password = getpass.getpass("Password (at least 14 characters): ")
        if password != getpass.getpass("Confirm password: "):
            parser.error("Passwords differ")
        store.user(args.name, password, args.role, not args.disable)
        print("Account updated; previous sessions revoked.")
    elif args.command == "backup":
        store.backup(private_path(args.destination))
        print("Private backup created. Protect it like the original database.")
    else:
        server = make_server(store, load_index(), args.port)
        print(f"Private loopback workbench: http://127.0.0.1:{server.server_port}/ — dry-run notifications only", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
