"""Bounded official-source enrichment; failed refreshes retain last known values."""
import argparse
import copy
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

if __package__:
    from . import fetch_feed as rules
    from .evidence import PARSER_VERSION, digest, timestamp
else:
    import fetch_feed as rules
    from evidence import PARSER_VERSION, digest, timestamp

ROOT = Path(__file__).resolve().parents[1]
CACHE_FILE = ROOT / "data" / "enrichment-cache.json"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
EPSS_URL = "https://api.first.org/data/v1/epss"
LIMIT = 8 * 1024 * 1024
CVE_RX = re.compile(r"\bCVE-\d{4}-\d{4,}\b", re.I)
# What "the advisory changed" means: one of these, and nothing else. The
# first cache hashed the whole page, and on 2026-09-21 every one of the 28
# advisories came back with a different page hash and byte-identical fields
# -- TWCERT had changed its template. A revision bump for that would have
# marked all 28 as revised and revoked every event override for a change no
# reader could see. page_hash is kept for debugging, outside the comparison.
ADVISORY_CONTENT_FIELDS = ("tvn_id", "cves", "affected_products", "affected_versions", "remediation", "cvss", "disclosed_at")


def advisory_content(value):
    """The extracted fields of an advisory record, and only those."""
    value = value or {}
    return {field: value.get(field) for field in ADVISORY_CONTENT_FIELDS}


def advisory_content_hash(value):
    return digest(json.dumps(advisory_content(value), sort_keys=True, ensure_ascii=False))


def allowed(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.username or p.password or p.port not in (None, 443) or p.fragment:
        return False
    return ((p.hostname == "www.twcert.org.tw" and re.fullmatch(r"/tw/cp-132-\d+-[\w-]+\.html", p.path) and not p.query)
            or (p.hostname == "www.cisa.gov" and p.path == "/sites/default/files/feeds/known_exploited_vulnerabilities.json" and not p.query)
            or (p.hostname == "api.first.org" and p.path == "/data/v1/epss"))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def build_opener(proxies=None):
    """No redirects are followed here (get() walks them itself, checking each
    against the allowlist), and the socket is opened by the fetcher's checked
    connections: the name is resolved once, and refused unless every answer
    is a public address. The allowlist decides which names; this decides
    which addresses. `proxies` is for tests."""
    handlers = [NoRedirect(), rules.CheckedHTTPHandler, rules.CheckedHTTPSHandler]
    if proxies is not None:
        handlers.append(urllib.request.ProxyHandler(proxies))
    return urllib.request.build_opener(*handlers)


OPENER = build_opener()


def get(url, transport="urllib"):
    """Every hop is checked before connecting. TLS verification remains enabled.

    The curl transport is the exception to the address check: it exists for a
    maintainer's Windows machine, where curl resolves the name itself."""
    for _ in range(4):
        if not allowed(url):
            raise ValueError("URL outside official enrichment allowlist")
        if transport == "curl":
            # No -L: redirects cannot bypass the allowlist. curl uses OS trust on Windows.
            result = subprocess.run(["curl.exe", "--silent", "--show-error", "--fail", "--proto", "=https", "--max-time", "25", "--max-filesize", str(LIMIT), "--write-out", "\n%{http_code}", url], capture_output=True, timeout=30, check=True)
            body, code = result.stdout.rsplit(b"\n", 1)
            if code != b"200" or len(body) > LIMIT:
                raise ValueError("Unexpected response or size")
            return body
        try:
            with OPENER.open(urllib.request.Request(url, headers={"User-Agent": "DarkWatch/1.0 official advisory enrichment"}), timeout=25) as response:
                body = response.read(LIMIT + 1)
                if len(body) > LIMIT:
                    raise ValueError("Response exceeds limit")
                return body
        except urllib.error.HTTPError as exc:
            if exc.code not in {301, 302, 303, 307, 308}:
                raise
            url = urllib.parse.urljoin(url, exc.headers.get("Location", ""))
    raise ValueError("Too many redirects")


class AdvisoryTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], [], None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip += 1
        if tag == "tr":
            self.row = []
        if tag in {"th", "td"}:
            self.cell = []
        if tag in {"br", "p", "li"} and self.cell is not None:
            self.cell.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.skip = max(0, self.skip - 1)
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append("\n".join(x.strip() for x in "".join(self.cell).splitlines() if x.strip()))
            self.cell = None
        if tag == "tr" and len(self.row) >= 2:
            self.rows.append(self.row)
            self.row = []

    def handle_data(self, data):
        if self.cell is not None and not self.skip:
            self.cell.append(data)


def parse_advisory(body, url):
    parser = AdvisoryTable()
    parser.feed(body.decode("utf-8-sig"))
    fields = {re.sub(r"\s+", " ", row[0]).strip(): row[1] for row in parser.rows}
    # A recognisable advisory with missing values is different from an unrelated page.
    if not fields.get("TVN ID") or not any(k in fields for k in ("影響產品", "解決方法", "CVE ID")):
        raise ValueError("TWCERT table contract changed or not an advisory")
    affected = fields.get("影響產品") or None
    versions = affected if affected and re.search(r"版本|以前|以後|\bv\d|\bV\d", affected) else None
    record = {"tvn_id": fields["TVN ID"],
              "cves": sorted(set(CVE_RX.findall(fields.get("CVE ID", "").upper()))),
              "affected_products": affected, "affected_versions": versions,
              "remediation": fields.get("解決方法") or None,
              "cvss": fields.get("CVSS") or None,
              "disclosed_at": fields.get("公開日期") or None,
              "source_url": url,
              "field_status": {**{k: "known" if fields.get(v) else "unknown" for k, v in {"affected_products": "影響產品", "remediation": "解決方法", "cvss": "CVSS", "cves": "CVE ID"}.items()}, "affected_versions": "source_text" if versions else "unknown"}}
    record["content_hash"] = advisory_content_hash(record)
    record["page_hash"] = digest(body.decode("utf-8-sig"))
    return record


def load_cache(path=CACHE_FILE):
    if not path.exists():
        return {"schema_version": 1, "advisories": {}, "kev": {}, "epss": {}}
    cache = json.loads(path.read_text(encoding="utf-8"))
    # Migrate the initial raw table-cell field without pretending to re-fetch.
    for record in cache.get("advisories", {}).values():
        value = record.get("value", {})
        if value and "affected_products" not in value:
            raw = value.get("affected_versions")
            value["affected_products"] = raw
            value["affected_versions"] = raw if raw and re.search(r"版本|以前|以後|\bv\d|\bV\d", raw) else None
            value.setdefault("field_status", {})["affected_versions"] = "source_text" if value["affected_versions"] else "unknown"
    return cache


def advisory_update(body, url, old):
    value = parse_advisory(body, url)
    for field in ("cves", "affected_versions", "remediation", "cvss"):
        if old.get("value", {}).get(field) and not value.get(field):
            raise ValueError(f"Previously available {field} disappeared; review source/parser")
    return value


def stale(record, now, hours=24):
    at = timestamp(record.get("checked_at"))
    return at is None or (now - at).total_seconds() > hours * 3600


def refresh_record(old, operation, now, content=None):
    """Commit only validated data; preserve prior body, date and revision on error.

    `content` projects a value onto the part whose change counts as a
    revision (advisory_content for advisories). Without it the whole value is
    compared, which is right for KEV and EPSS and was wrong for advisories.
    """
    stamp = now.isoformat().replace("+00:00", "Z")
    view = content or (lambda value: value)
    try:
        value = operation()
        result = {"value": value, "checked_at": stamp, "attempted_at": stamp, "status": "ok", "parser_version": PARSER_VERSION, "schema_version": 1}
        changed = old.get("value") is not None and view(old["value"]) != view(value)
        result["revision"] = old.get("revision", 1) + int(changed)
        result["previous_hash"] = digest(json.dumps(view(old["value"]), sort_keys=True)) if changed else old.get("previous_hash")
        return result
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        return {**old, "attempted_at": stamp, "status": "stale_cache" if old.get("value") is not None else "unknown", "error": f"{type(exc).__name__}: {str(exc)[:180]}"}


def parse_kev(body):
    data = json.loads(body)
    rows = data["vulnerabilities"]
    if not isinstance(rows, list) or not rows or data.get("count") != len(rows) or not timestamp(data.get("dateReleased")):
        raise ValueError("Invalid KEV catalog contract")
    result = {}
    for row in rows:
        if not CVE_RX.fullmatch(row.get("cveID", "")):
            raise ValueError("Invalid KEV CVE")
        result[row["cveID"]] = {k: row.get(k) for k in ("dateAdded", "dueDate", "requiredAction", "knownRansomwareCampaignUse")}
    return {"catalog_version": data.get("catalogVersion"), "date_released": data["dateReleased"], "entries": result}


def parse_epss(body):
    data = json.loads(body)
    if data.get("status") != "OK" or not isinstance(data.get("data"), list):
        raise ValueError("Invalid EPSS response")
    result = {}
    for row in data["data"]:
        cve, probability, percentile = row["cve"], float(row["epss"]), float(row["percentile"])
        if not CVE_RX.fullmatch(cve) or not 0 <= probability <= 1 or not 0 <= percentile <= 1:
            raise ValueError("Invalid EPSS row")
        datetime.strptime(row["date"], "%Y-%m-%d")
        result[cve] = {"probability": probability, "percentile": percentile, "date": row["date"]}
    return result


def enrich(feed, cache, refresh=False, transport="urllib", now=None):
    now = now or datetime.now(timezone.utc)
    cache = copy.deepcopy(cache)
    for group in ("advisories", "epss", "kev"):
        cache.setdefault(group, {})
    # One bounded batch, existing feed order; at most 40 pages per run, cached for a day.
    wanted = [p for p in feed["posts"] if p.get("handle") == "twcertcc"][:40]
    for post in wanted:
        url = post["url"]
        old = cache["advisories"].get(url, {})
        if refresh and stale(old, now):
            cache["advisories"][url] = refresh_record(old, lambda: advisory_update(get(url, transport), url, old), now, content=advisory_content)
            time.sleep(0.2)
    cves = set()
    for post in feed["posts"]:
        cves.update(post.get("iocs", {}).get("cves", []))
        if post.get("handle") == "twcertcc":
            record = cache["advisories"].get(post["url"], {})
            cves.update(record.get("value", {}).get("cves", []))
    if refresh and stale(cache["kev"], now):
        cache["kev"] = refresh_record(cache["kev"], lambda: parse_kev(get(KEV_URL, transport)), now)
    # Small, explicit CVE batches; never one API request per CVE or a full EPSS crawl.
    pending = sorted(cve for cve in cves if stale(cache["epss"].get(cve, {}), now))[:500]
    if refresh:
        for offset in range(0, len(pending), 50):
            batch = pending[offset:offset + 50]
            url = EPSS_URL + "?" + urllib.parse.urlencode({"cve": ",".join(batch), "limit": 100})
            response = refresh_record({}, lambda: parse_epss(get(url, transport)), now)
            for cve in batch:
                old = cache["epss"].get(cve, {})
                if response["status"] == "ok" and cve not in response["value"] and old.get("value"):
                    cache["epss"][cve] = {**old, "attempted_at": response["attempted_at"], "status": "stale_cache", "error": "Previously available CVE missing from EPSS response"}
                elif response["status"] == "ok":
                    cache["epss"][cve] = {**response, "value": response["value"].get(cve)}
                else:
                    cache["epss"][cve] = {**old, "attempted_at": response["attempted_at"], "status": "stale_cache" if old.get("value") else "unknown", "error": response.get("error")}
    kev = cache["kev"]
    for post in feed["posts"]:
        advisory = cache["advisories"].get(post.get("url"), {}) if post.get("handle") == "twcertcc" else {}
        ids = sorted(set(post.get("iocs", {}).get("cves", [])) | set(advisory.get("value", {}).get("cves", [])))
        post["enrichment"] = {"schema_version": 1, "parser_version": PARSER_VERSION, "rules_version": feed["rules_version"],
                              "advisory": advisory or None, "cves": []}
        for cve in ids:
            epss = copy.deepcopy(cache["epss"].get(cve, {}))
            epss["stale"] = stale(epss, now)
            score_date = (epss.get("value") or {}).get("date")
            if score_date:
                age = now - datetime.strptime(score_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                epss["stale"] = epss["stale"] or age.total_seconds() > 48 * 3600
            entry = kev.get("value", {}).get("entries", {}).get(cve)
            post["enrichment"]["cves"].append({"cve": cve,
                "kev": {"listed": bool(entry) if kev.get("value") else None, "entry": entry,
                        "checked_at": kev.get("checked_at"), "catalog_date": kev.get("value", {}).get("date_released"), "stale": stale(kev, now), "status": kev.get("status", "unknown"), "source_url": KEV_URL},
                "epss": {**epss, "source_url": EPSS_URL}})
        if advisory:
            post["enrichment"]["advisory"] = {**advisory, "stale": stale(advisory, now)}
    cache.update(schema_version=1, parser_version=PARSER_VERSION, rules_version=feed["rules_version"])
    return feed, cache


def validate_enrichment(feed):
    errors = []
    for post in feed.get("posts", []):
        info = post.get("enrichment")
        if not info:
            errors.append(f"{post.get('id')}: missing enrichment state")
            continue
        if info.get("schema_version") != 1 or info.get("parser_version") != PARSER_VERSION or info.get("rules_version") != feed.get("rules_version"):
            errors.append(f"{post.get('id')}: enrichment version mismatch")
        advisory = info.get("advisory") or {}
        value = advisory.get("value") or {}
        if value and (post.get("handle") != "twcertcc" or value.get("source_url") != post.get("url") or not allowed(value.get("source_url", ""))):
            errors.append(f"{post.get('id')}: advisory source mismatch")
        expected = set(post.get("iocs", {}).get("cves", [])) | set(value.get("cves", []))
        if {r.get("cve") for r in info.get("cves", [])} != expected:
            errors.append(f"{post.get('id')}: enrichment CVE mismatch")
        for row in info.get("cves", []):
            probability = (row.get("epss", {}).get("value") or {}).get("probability")
            if probability is not None and (isinstance(probability, bool) or not isinstance(probability, (int, float)) or not 0 <= probability <= 1):
                errors.append(f"{post.get('id')}: invalid EPSS probability")
            if row.get("kev", {}).get("listed") not in (True, False, None):
                errors.append(f"{post.get('id')}: invalid KEV membership")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--transport", choices=("urllib", "curl"), default="urllib")
    args = parser.parse_args()
    feed = rules.load_existing()
    previous = copy.deepcopy(feed)
    rules.annotate(feed, previous, rules.source_registry(rules.ACCOUNTS, rules.RETIRED_ACCOUNTS, rules.RULES_VERSION))
    feed, cache = enrich(feed, load_cache(), args.refresh, args.transport)
    rules.write_atomic(ROOT / "data" / "source-registry.json", json.dumps(feed["source_registry"], ensure_ascii=False, indent=2) + "\n")
    rules.write_atomic(CACHE_FILE, json.dumps(cache, ensure_ascii=False, indent=1) + "\n")
    rules.write_feed(feed)
    print(f"Enriched {len(feed['posts'])} posts; advisories: {len(cache['advisories'])}, EPSS lookups: {len(cache['epss'])}")


if __name__ == "__main__":
    main()
