"""Private, single-tenant collaboration store. Never imported by public generators."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROLES = {"viewer", "analyst", "admin"}
STATES = {"unread", "verify", "tracking", "closed"}
ITERATIONS = 600000


class TeamError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def serialize(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def text(value, maximum=200, minimum=0):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise TeamError(400, "Invalid text length")
    return value.strip()


def private_file(path):
    """Create `path` readable by its owner only, or tighten it if it exists.

    sqlite3.connect() creates a database with the process umask, normally
    0644, and the directory came out 0755: password hashes, session rows and
    private notes were readable by every account on the machine. SQLite gives
    its -wal and -shm files the mode of the main file, so fixing this one
    covers them. A directory that already exists is left alone -- it may be
    one the operator shares on purpose. chmod is a no-op on Windows, where
    the default location is already inside the user's profile.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
    os.chmod(path, 0o600)


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()


class Connection(sqlite3.Connection):
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        private_file(self.path)
        with self.connect() as db:
            if db.execute("PRAGMA user_version").fetchone()[0] not in {0, 1}:
                raise TeamError(500, "Unsupported private database schema")
            db.executescript("""
            PRAGMA user_version=1;
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,role TEXT NOT NULL,salt TEXT NOT NULL,password TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user TEXT NOT NULL,csrf TEXT NOT NULL,expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS attempts(bucket TEXT PRIMARY KEY,failures INTEGER NOT NULL,until_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS watches(id TEXT PRIMARY KEY,revision INTEGER NOT NULL,body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,revision INTEGER NOT NULL,body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS revisions(collection TEXT NOT NULL,id TEXT NOT NULL,revision INTEGER NOT NULL,body TEXT NOT NULL,PRIMARY KEY(collection,id,revision));
            CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,target TEXT NOT NULL,payload_hash TEXT NOT NULL,previous TEXT NOT NULL,hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS deliveries(id INTEGER PRIMARY KEY AUTOINCREMENT,event_id TEXT NOT NULL,event_version INTEGER NOT NULL,watch_id TEXT NOT NULL,watch_revision INTEGER NOT NULL,at TEXT NOT NULL,body TEXT NOT NULL,UNIQUE(event_id,event_version,watch_id));
            CREATE TABLE IF NOT EXISTS trial(id TEXT PRIMARY KEY,created TEXT NOT NULL,snapshot TEXT NOT NULL,body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS labels(trial_id TEXT NOT NULL,event_id TEXT NOT NULL,reviewer TEXT NOT NULL,revision INTEGER NOT NULL,body TEXT NOT NULL,PRIMARY KEY(trial_id,event_id,reviewer));
            CREATE TABLE IF NOT EXISTS adjudications(trial_id TEXT NOT NULL,event_id TEXT NOT NULL,revision INTEGER NOT NULL,body TEXT NOT NULL,PRIMARY KEY(trial_id,event_id));
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10, factory=Connection)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def transaction(self):
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def audit(self, db, actor, action, target, payload):
        previous = db.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        entry = {"at": stamp(), "actor": actor, "action": action, "target": target,
                 "payload_hash": sha(serialize(payload)), "previous": previous[0] if previous else ""}
        db.execute("INSERT INTO audit(at,actor,action,target,payload_hash,previous,hash) VALUES(?,?,?,?,?,?,?)", (*entry.values(), sha(serialize(entry))))

    def principal(self, db, user, allowed=ROLES):
        row = db.execute("SELECT name,role,active FROM users WHERE name=?", (user,)).fetchone()
        if not row or not row["active"] or row["role"] not in allowed:
            raise TeamError(403, "Role not permitted")
        return dict(row)

    def user(self, name, password, role, active=True):
        """Trusted operator CLI only; password rotation revokes every session."""
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", name) or role not in ROLES:
            raise TeamError(400, "Invalid account or role")
        text(password, 256, 14)
        salt = secrets.token_hex(16)
        encoded = password_hash(password, salt)
        with self.transaction() as db:
            db.execute("INSERT INTO users VALUES(?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET role=excluded.role,salt=excluded.salt,password=excluded.password,active=excluded.active", (name, role, salt, encoded, int(active)))
            db.execute("DELETE FROM sessions WHERE user=?", (name,))
            self.audit(db, "local-operator", "account_rotated", name, {"role": role, "active": active})

    def login(self, name, password, peer):
        text(name, 64, 1)
        text(password, 256, 1)
        now = time.time()
        buckets = [sha("user:" + name), sha("peer:" + peer)]
        with self.transaction() as db:
            for bucket in buckets:
                attempt = db.execute("SELECT * FROM attempts WHERE bucket=?", (bucket,)).fetchone()
                if attempt and attempt["until_at"] > now and attempt["failures"] >= 5:
                    raise TeamError(429, "Too many attempts; retry after five minutes")
            row = db.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()
            candidate = password_hash(password, row["salt"] if row else "00" * 16)
            valid = row and row["active"] and hmac.compare_digest(candidate, row["password"])
            if not valid:
                # A fixed five-minute window from the first failure. Pushing
                # until_at forward on every failure let anything on the machine
                # keep an analyst locked out indefinitely with one wrong
                # password every few minutes; the server is loopback-only, so
                # every peer is 127.0.0.1 and the peer bucket cannot tell
                # callers apart. A fixed window still caps guessing at five
                # tries per five minutes.
                for bucket in buckets:
                    db.execute("INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET failures=CASE WHEN until_at<=? THEN 1 ELSE failures+1 END,until_at=CASE WHEN until_at<=? THEN ? ELSE until_at END", (bucket, now + 300, now, now, now + 300))
                self.audit(db, "unauthenticated", "login_failed", sha(name), {})
            else:
                db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
                db.execute("DELETE FROM attempts WHERE bucket=?", (buckets[0],))
                token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
                db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (sha(token), name, csrf, now + 8 * 3600))
                self.audit(db, name, "login", name, {})
        if not valid:
            raise TeamError(401, "Invalid credentials")
        return token, csrf

    def session(self, token, csrf=None):
        with self.connect() as db:
            row = db.execute("SELECT user,csrf,expires FROM sessions WHERE token=?", (sha(token),)).fetchone()
            if not row or row["expires"] <= time.time():
                raise TeamError(401, "Login required")
            principal = self.principal(db, row["user"])
            if csrf is not None and not hmac.compare_digest(csrf, row["csrf"]):
                raise TeamError(403, "Invalid CSRF token")
            return {**principal, "csrf": row["csrf"]}

    def logout(self, token):
        with self.transaction() as db:
            row = db.execute("SELECT user FROM sessions WHERE token=?", (sha(token),)).fetchone()
            db.execute("DELETE FROM sessions WHERE token=?", (sha(token),))
            if row:
                self.audit(db, row["user"], "logout", row["user"], {})

    def list(self, user, table):
        if table not in {"watches", "cases"}:
            raise TeamError(400, "Unknown collection")
        with self.connect() as db:
            self.principal(db, user)
            return [json.loads(r[0]) for r in db.execute("SELECT body FROM " + table + " ORDER BY id")]

    def save(self, user, table, identity, expected, body):
        if table not in {"watches", "cases"} or type(expected) is not int or expected < 0:
            raise TeamError(400, "Collection and expected_revision required")
        if table == "watches":
            if identity and not re.fullmatch(r"watch-[a-f0-9]{24}", identity):
                raise TeamError(400, "Invalid watch ID")
            identity = identity or "watch-" + secrets.token_hex(12)
            terms = body.get("terms", [])
            exclusions = body.get("exclusions", [])
            if not isinstance(terms, list) or not 1 <= len(terms) <= 30 or not isinstance(exclusions, list) or len(exclusions) > 30:
                raise TeamError(400, "Provide 1–30 aliases or domains")
            clean = {"name": text(body.get("name"), 120, 1), "terms": [text(v, 120, 2) for v in terms],
                     "exclusions": [text(v, 120, 2) for v in exclusions], "notes": text(body.get("notes", ""), 4000),
                     "owner": text(body.get("owner", ""), 64), "enabled": body.get("enabled", False),
                     "criticality": body.get("criticality", "normal"), "services": text(body.get("services", ""), 1000)}
            if type(clean["enabled"]) is not bool or clean["criticality"] not in {"normal", "important", "critical"}:
                raise TeamError(400, "Invalid watch settings")
        else:
            if not re.fullmatch(r"evt-[a-f0-9]{24}", identity or ""):
                raise TeamError(400, "Invalid event ID")
            clean = {"status": body.get("status"), "owner": text(body.get("owner", ""), 64),
                     "notes": text(body.get("notes", ""), 10000), "event_version": body.get("event_version")}
            if clean["status"] not in STATES or type(clean["event_version"]) is not int or clean["event_version"] < 1:
                raise TeamError(400, "Invalid case state or event version")
        with self.transaction() as db:
            self.principal(db, user, {"analyst", "admin"})
            if clean["owner"]:
                self.principal(db, clean["owner"], {"analyst", "admin"})
            current = db.execute("SELECT revision FROM " + table + " WHERE id=?", (identity,)).fetchone()
            if expected != (current[0] if current else 0):
                raise TeamError(409, "Revision conflict; reload before editing")
            clean.update(id=identity, revision=expected + 1, updated_at=stamp(), updated_by=user)
            db.execute("INSERT INTO " + table + " VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,body=excluded.body", (identity, expected + 1, serialize(clean)))
            db.execute("INSERT INTO revisions VALUES(?,?,?,?)", (table, identity, expected + 1, serialize(clean)))
            self.audit(db, user, "save_" + table, identity, clean)
        return clean

    def history(self, user, collection, identity):
        if collection not in {"watches", "cases"}:
            raise TeamError(400, "Invalid collection")
        with self.connect() as db:
            self.principal(db, user)
            return [json.loads(row[0]) for row in db.execute("SELECT body FROM revisions WHERE collection=? AND id=? ORDER BY revision", (collection, identity))]

    @staticmethod
    def match(row, watch):
        """Literal boundary matches are candidates, never verified supplier exposure."""
        fields = [("entity", e) for e in row["entities"]] + [("title", row["title"]), ("translation", row.get("title_zh", ""))]
        def found(term, value):
            # CJK has no mandatory whitespace boundary. Latin names/domains do.
            pattern = re.escape(term)
            if re.fullmatch(r"[\x00-\x7f]+", term):
                pattern = r"(?<![\w.-])" + pattern + r"(?![\w.-])"
            return re.search(pattern, value, re.I)
        if any(found(term, value) for term in watch["exclusions"] for _, value in fields):
            return []
        return [{"term": term, "field": field, "excerpt": value[:300], "confidence": "candidate_manual_verification_required"}
                for term in watch["terms"] for field, value in fields if found(term, value)]

    def dry_run(self, user, index):
        output = []
        now = datetime.now(timezone.utc)
        with self.transaction() as db:
            self.principal(db, user, {"analyst", "admin"})
            watches = [json.loads(r[0]) for r in db.execute("SELECT body FROM watches")]
            for watch in watches:
                if not watch["enabled"]:
                    continue
                for row in index["rows"]:
                    updated = row.get("updated_at") or row.get("published_at")
                    try:
                        when = datetime.fromisoformat(updated.replace("Z", "+00:00"))
                        if when.tzinfo is None or not now - timedelta(hours=24) <= when <= now + timedelta(minutes=5):
                            continue
                    except (AttributeError, ValueError):
                        continue
                    matches = self.match(row, watch)
                    if not matches:
                        continue
                    record = {"event_id": row["event_id"], "event_version": row["version"], "watch_id": watch["id"],
                              "watch_revision": watch["revision"], "snapshot": index["snapshot"], "title": row["title"],
                              "evidence_status": row["evidence_status"], "priority": row["priority"], "why": matches,
                              "status": "dry_run", "sent": False, "owner": watch["owner"], "at": stamp(), "window_hours": 24, "source_fetched_at": index.get("fetched_at"), "source_health": index.get("source_health", "unknown")}
                    cursor = db.execute("INSERT OR IGNORE INTO deliveries(event_id,event_version,watch_id,watch_revision,at,body) VALUES(?,?,?,?,?,?)", (row["event_id"], row["version"], watch["id"], watch["revision"], record["at"], serialize(record)))
                    if cursor.rowcount:
                        output.append(record)
            self.audit(db, user, "digest_dry_run", index["snapshot"], {"new_records": len(output)})
        return output

    def deliveries(self, user):
        with self.connect() as db:
            self.principal(db, user)
            return [json.loads(r[0]) for r in db.execute("SELECT body FROM deliveries ORDER BY id DESC LIMIT 1000")]

    def create_trial(self, user, identity, index, cutoff, count=100):
        identity = text(identity, 80, 1)
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", identity) or type(count) is not int or not 1 <= count <= 200:
            raise TeamError(400, "Invalid trial ID or size")
        try:
            after = datetime.fromisoformat(cutoff.replace("Z", "+00:00"))
            if after.tzinfo is None:
                raise ValueError()
        except (ValueError, AttributeError):
            raise TeamError(400, "Cutoff requires a timezone")
        rows = [r for r in index["rows"] if r.get("published_at") and datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")) > after]
        rows.sort(key=lambda r: sha(identity + ":" + r["event_id"]))
        # Freeze one event group as a unit; never sample individual reposts separately.
        frozen = [{k: r[k] for k in ("event_id", "version", "title", "published_at", "source_item_ids")} for r in rows[:count]]
        body = {"id": identity, "cutoff": cutoff, "requested": count, "selected": len(frozen), "events": frozen,
                "schema_version": 1, "rubric_version": "2026-09-20.4", "snapshot": index["snapshot"], "created_at": stamp(),
                "sampling": "deterministic event sample after operator-declared development cutoff; not population-weighted", "human_review_complete": False}
        with self.transaction() as db:
            self.principal(db, user, {"admin"})
            watches = [json.loads(r[0]) for r in db.execute("SELECT body FROM watches")]
            active = [watch for watch in watches if watch["enabled"]]
            body["watch_versions"] = {watch["id"]: watch["revision"] for watch in active}
            body["predictions"] = {row["event_id"]: any(self.match(row, watch) for watch in active) for row in rows[:count]}
            try:
                db.execute("INSERT INTO trial VALUES(?,?,?,?)", (identity, body["created_at"], index["snapshot"], serialize(body)))
            except sqlite3.IntegrityError:
                raise TeamError(409, "Trial exists and is immutable")
            self.audit(db, user, "create_trial", identity, body)
        return {key: value for key, value in body.items() if key != "predictions"}

    def trial(self, user, identity):
        with self.connect() as db:
            self.principal(db, user, {"analyst", "admin"})
            row = db.execute("SELECT body FROM trial WHERE id=?", (identity,)).fetchone()
            if not row:
                raise TeamError(404, "Trial not found")
            result = json.loads(row[0])
            result.pop("predictions", None)
            result["own_labels"] = [json.loads(r[0]) for r in db.execute("SELECT body FROM labels WHERE trial_id=? AND reviewer=?", (identity, user))]
            # Never reveal other reviewers' labels through the annotation endpoint.
            return result

    def label(self, user, trial_id, event_id, expected, answer):
        if type(expected) is not int or expected < 0 or type(answer.get("relevant")) is not bool or type(answer.get("useful")) is not bool:
            raise TeamError(400, "Boolean relevant/useful and expected_revision required")
        reason = text(answer.get("reason"), 2000, 1)
        with self.transaction() as db:
            self.principal(db, user, {"analyst", "admin"})
            trial = db.execute("SELECT body FROM trial WHERE id=?", (trial_id,)).fetchone()
            if not trial or event_id not in {r["event_id"] for r in json.loads(trial[0])["events"]}:
                raise TeamError(404, "Event is not in the frozen trial")
            if db.execute("SELECT 1 FROM adjudications WHERE trial_id=? AND event_id=?", (trial_id, event_id)).fetchone():
                raise TeamError(409, "Adjudicated labels are frozen; create a new trial for a new rubric")
            existing_reviewers = [r[0] for r in db.execute("SELECT reviewer FROM labels WHERE trial_id=? AND event_id=?", (trial_id, event_id))]
            if len(existing_reviewers) >= 2:
                raise TeamError(409, "Two submitted labels are frozen for adjudication")
            old = db.execute("SELECT revision FROM labels WHERE trial_id=? AND event_id=? AND reviewer=?", (trial_id, event_id, user)).fetchone()
            if expected != (old[0] if old else 0):
                raise TeamError(409, "Label revision conflict")
            body = {"event_id": event_id, "reviewer": user, "revision": expected + 1, "relevant": answer["relevant"], "useful": answer["useful"], "reason": reason, "at": stamp()}
            db.execute("INSERT INTO labels VALUES(?,?,?,?,?) ON CONFLICT(trial_id,event_id,reviewer) DO UPDATE SET revision=excluded.revision,body=excluded.body", (trial_id, event_id, user, expected + 1, serialize(body)))
            self.audit(db, user, "label", trial_id + ":" + event_id, body)
        return body

    def adjudicate(self, user, trial_id, event_id, answer):
        if type(answer.get("relevant")) is not bool or type(answer.get("useful")) is not bool:
            raise TeamError(400, "Boolean answers required")
        reason = text(answer.get("reason"), 2000, 1)
        with self.transaction() as db:
            self.principal(db, user, {"admin"})
            labels = [json.loads(r[0]) for r in db.execute("SELECT body FROM labels WHERE trial_id=? AND event_id=?", (trial_id, event_id))]
            if len(labels) < 2:
                raise TeamError(409, "Two independent accounts must submit before adjudication")
            if user in {label["reviewer"] for label in labels}:
                raise TeamError(403, "Adjudicator must not be one of the original reviewers")
            body = {"event_id": event_id, "reviewer": user, "relevant": answer["relevant"], "useful": answer["useful"], "reason": reason, "at": stamp(), "labels": labels}
            try:
                db.execute("INSERT INTO adjudications VALUES(?,?,1,?)", (trial_id, event_id, serialize(body)))
            except sqlite3.IntegrityError:
                raise TeamError(409, "Adjudication is immutable")
            self.audit(db, user, "adjudicate", trial_id + ":" + event_id, body)
        return body

    def report(self, user, trial_id):
        with self.connect() as db:
            self.principal(db, user, {"admin"})
            trial = db.execute("SELECT body FROM trial WHERE id=?", (trial_id,)).fetchone()
            if not trial:
                raise TeamError(404, "Trial not found")
            frozen = json.loads(trial[0])
            labels = [json.loads(r[0]) for r in db.execute("SELECT body FROM labels WHERE trial_id=?", (trial_id,))]
            grouped = {e["event_id"]: [r for r in labels if r["event_id"] == e["event_id"]] for e in frozen["events"]}
            double = [values for values in grouped.values() if len(values) >= 2]
            disagreement = sum(len({(v["relevant"], v["useful"]) for v in values}) > 1 for values in double)
            adjudicated = [json.loads(r[0]) for r in db.execute("SELECT body FROM adjudications WHERE trial_id=?", (trial_id,))]
            elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(frozen["created_at"])).total_seconds() / 86400
            counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
            for decision in adjudicated:
                predicted = frozen.get("predictions", {}).get(decision["event_id"], False)
                key = "tp" if predicted and decision["relevant"] else "fp" if predicted else "fn" if decision["relevant"] else "tn"
                counts[key] += 1
            return {"trial_id": trial_id, "selected_events": frozen["selected"], "double_labeled": len(double),
                    "disagreements": disagreement, "adjudicated": len(adjudicated), "labels": [label for group in double for label in group], "decisions": adjudicated,
                    "elapsed_days": round(elapsed, 2), "two_week_window_elapsed": elapsed >= 14,
                    "notification_gate": "dry_run_only; manual two-week workload, false-positive and miss review still required",
                    "confusion_counts": counts, "adjudicated_denominator": len(adjudicated), "watch_count": len(frozen.get("watch_versions", {})),
                    "precision": counts["tp"] / (counts["tp"] + counts["fp"]) if counts["tp"] + counts["fp"] else None,
                    "recall": counts["tp"] / (counts["tp"] + counts["fn"]) if counts["tp"] + counts["fn"] else None,
                    "quality_claim": "Adjudicated sample only, no population weighting or confidence interval; not incident truth"}

    def audit_log(self, user):
        with self.connect() as db:
            self.principal(db, user, {"admin"})
            rows = [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY seq")]
        previous = ""
        for row in rows:
            body = {k: row[k] for k in ("at", "actor", "action", "target", "payload_hash", "previous")}
            if row["previous"] != previous or row["hash"] != sha(serialize(body)):
                raise TeamError(500, "Audit chain verification failed")
            previous = row["hash"]
        return {"verified": True, "records": rows, "head": previous, "limitation": "Local integrity check, not protection against a privileged database operator"}

    def backup(self, target):
        target = Path(target)
        if target.exists():
            raise TeamError(409, "Backup destination exists")
        private_file(target)
        with self.connect() as source, sqlite3.connect(target, factory=Connection) as destination:
            source.backup(destination)
