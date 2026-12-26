"""Bounded offline source notes. No URL fetching, trade inputs or automatic attribution."""
import argparse
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from tools import domain_sources, selected
from tools.kucoin import utc

LIMIT = 8
MAX_HTML = 262144
UNLOCK = re.compile(
    r'\b(?:unlock(?:ing|s)?(?: of)?|release of)\s+'
    r'([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,22})(\.[0-9]{1,18})?\s+'
    r'([A-Z0-9]{2,10})\s+(?:on|at)\s+(20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ)\b',
    re.I | re.ASCII)


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r'20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z', value):
        raise ValueError("UTC")
    return utc(datetime.fromisoformat(value).timestamp())


def extract(html):
    if not isinstance(html, str) or not html.strip():
        return None, "NO_BODY"
    if len(html) > MAX_HTML or len(html.encode("utf-8", "replace")) > MAX_HTML:
        return None, "TOO_LARGE"
    try:
        from trafilatura import extract as read
        if not re.search(r"<(?:html|body)\b", html, re.I):
            html = "<html><body><main>" + html + "</main></body></html>"
        text = read(html, fast=True, include_comments=False, include_links=False,
                    include_images=False, with_metadata=False, favor_precision=True)
    except ImportError:
        return None, "EXTRACTOR_UNAVAILABLE"
    except Exception:
        # Optional third-party parser errors must not discard the original feed.
        return None, "EXTRACTION_FAILED"
    if not text or not text.strip():
        return None, "NO_TEXT"
    return " ".join(text.split()), "EXTRACTED"


def supply(note, text, profile, api):
    matches = list(UNLOCK.finditer(text))
    if re.search(r"\b(cancelled|canceled|postponed|not|denied|rumou?r|unconfirmed)\b", text, re.I) and matches:
        note["supply_check"] = "AMBIGUOUS_OR_INCOMPLETE"
        return
    if len(matches) != 1:
        if re.search(r'\b(unlock\w*|release of)\b', text, re.I):
            note["supply_check"] = "AMBIGUOUS_OR_INCOMPLETE"
        return
    whole, fraction, unit, date = matches[0].groups()
    amount = whole.replace(",", "") + (fraction or "")
    if unit != profile["symbol"] or Decimal(amount) <= 0:
        note["supply_check"] = "UNIT_OR_AMOUNT_MISMATCH"
        return
    try:
        event = timestamp(date)
    except ValueError:
        note["supply_check"] = "INVALID_EVENT_TIME"
        return
    note.update(event_at=event, amount=amount, unit=unit, supply_check="NO_API_MATCH")
    if not note["published"]:
        note["supply_check"] = "MISSING_PUBLICATION"
    elif api and api.get("upcoming"):
        when, kind = api["upcoming"][0]
        same = (kind == "unlock" and api.get("unit") == unit and
                timestamp(when) == event and Decimal(api["amount"]) == Decimal(amount))
        note["supply_check"] = "MATCH" if same else "CONFLICT"


def summarize(profile, documents, api=None):
    """Treat dates as reported metadata. Reprints are not independent confirmations."""
    notes, seen = [], {}
    for doc in documents:
        if len(notes) == LIMIT:
            break
        note = dict(ref=doc["ref"], published=None, updated=None, retrieved_at=None)
        notes.append(note)
        try:
            note["retrieved_at"] = timestamp(doc["retrieved_at"])
            for field in ("published", "updated"):
                if doc.get(field):
                    note[field] = timestamp(doc[field])
            times = [datetime.fromisoformat(note[k]) for k in ("published", "updated", "retrieved_at") if note[k]]
            if times != sorted(times):
                raise ValueError("order")
        except (ValueError, KeyError, TypeError):
            note["status"] = "INVALID_TIME"
            continue
        text, note["status"] = extract(doc.get("html"))
        if not text:
            continue
        symbol, name = profile["symbol"], profile["name"]
        title = doc.get("title") or ""
        if not doc.get("issuer") and not (
                (name.casefold() != symbol.casefold() and re.search(r'\b'+re.escape(name)+r'\b', title, re.I))
                or re.search(r'\$'+re.escape(symbol)+r'\b', title)):
            note["status"] = "UNBOUND_ASSET"
            continue
        digest = sha256(text.casefold().encode()).hexdigest()
        note["topics"] = [k for k, (expr, _) in domain_sources.TOPICS.items()
                          if re.search(r'\b(?:'+expr+r')\b', text, re.I)]
        supply(note, text, profile, api)
        keys = [("body", digest)]
        if "event_at" in note:
            keys.append(("unlock", note["event_at"], Decimal(note["amount"]), note["unit"]))
        prior = next((seen[k] for k in keys if k in seen), None)
        if prior is not None:
            note.update(status="DUPLICATE", duplicate_of=prior)
        else:
            for key in keys:
                seen[key] = note["ref"]
    return dict(asset=profile["spot"], cmc_id=profile["cmc_id"], scope="HOST_REVIEW_ONLY",
                notes=notes, truncated=len(documents) > LIMIT)


def from_feeds(profile, facts, data):
    documents = []
    for key in ("release", "project_updates", "news", "wire", "secondary"):
        ref = "news/" + key
        fact = facts.get(ref, {})
        if not fact.get("articles"):
            continue
        bodies = {}
        for item in data.get(key, []):
            title = item.findtext("title", "").strip()[:240]
            body = item.findtext("encoded") or item.findtext("content") or item.findtext("description")
            bodies[title] = body if title not in bodies else None
        for i, article in enumerate(fact["articles"]):
            title = article["title"]
            documents.append(dict(ref=f"{ref}#{i}", title=title, html=bodies.get(title),
                                  issuer=key in ("release", "project_updates"),
                                  published=None if article.get("time_basis") == "update_only" else article["published"],
                                  updated=article.get("updated"), retrieved_at=fact["available_at"]))
            if len(documents) > LIMIT:
                return summarize(profile, documents, facts.get("fundamental/unlocks"))
    return summarize(profile, documents, facts.get("fundamental/unlocks"))


def issuer_url(profile, url):
    """Match exact publisher hosts. Shared infrastructure requires repository binding."""
    if not isinstance(url, str) or re.search(r'[\s\\]', url):
        return False
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.netloc != parsed.hostname:
        return False
    if parsed.hostname == "github.com":
        if "%" in parsed.path or ".." in parsed.path.split("/"):
            return False
        for key in ("official", "official_feed"):
            origin = urlsplit(profile[key])
            repo = origin.path.strip("/").split("/")[:2]
            if (origin.hostname == "github.com" and len(repo) == 2 and
                    parsed.path.startswith("/" + "/".join(repo) + "/releases/")):
                return True
        return False
    return parsed.hostname in {urlsplit(profile[k]).hostname for k in ("official", "official_feed")}


def unlock_snapshot(row):
    """Only numeric, normalized public schedule fields may leave the local archive."""
    try:
        (when, kind), = row["upcoming"]
        amount = Decimal(row["amount"])
        if (kind == "unlock" and re.fullmatch(r"[A-Z0-9]{2,10}", row["unit"])
                and amount.is_finite() and amount > 0 and -18 <= amount.as_tuple().exponent
                and amount.adjusted() < 22):
            return dict(event_at=timestamp(when), amount=format(amount, 'f'), unit=row["unit"])
    except (ValueError, KeyError, TypeError, ArithmeticError):
        pass
    return None


def comparison(profile, report, key):
    from tools.contracts import validate_share
    validate_share(report, allow_legacy=True)
    matches = [s for s in report["samples"] if s["analysis_id"] == key]
    if len(matches) != 1 or matches[0].get("asset") != profile["spot"]:
        raise ValueError("BINDING")
    source = matches[0]["observations"].get("fundamental/unlocks", {})
    item = source.get("unlock")
    if item is None:
        return None
    if not isinstance(item["amount"], str) or not re.fullmatch(r"[0-9]{1,22}(?:[.][0-9]{1,18})?", item["amount"]):
        raise ValueError("AMOUNT")
    api = dict(upcoming=[[item["event_at"], "unlock"]], amount=item["amount"], unit=item["unit"])
    if item["unit"] != profile["symbol"] or not unlock_snapshot(api):
        raise ValueError("SCHEDULE")
    return api


def pages(profile, rows, api=None):
    """Offline normalized Firecrawl HTML or locally supplied publisher HTML."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= LIMIT:
        raise ValueError("PAGES")
    docs = []
    for i, row in enumerate(rows):
        meta = row["metadata"]
        if not issuer_url(profile, meta["sourceURL"]):
            raise ValueError("SOURCE")
        if meta.get("url") and not issuer_url(profile, meta["url"]):
            raise ValueError("REDIRECT")
        if meta.get("statusCode", 200) != 200:
            raise ValueError("STATUS")
        docs.append(dict(ref=f"page#{i}", issuer=True, html=row["html"],
                         retrieved_at=row["retrieved_at"], published=row.get("published"),
                         updated=row.get("updated")))
    return summarize(profile, docs, api)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", choices=sorted(selected.REGISTRY), required=True)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--share", type=Path)
    parser.add_argument("--analysis-id")
    args = parser.parse_args()
    if (args.share is None) != (args.analysis_id is None):
        parser.error("--share and --analysis-id must be supplied together")
    from tools.analyze import decode
    try:
        with args.file.open("rb") as f:
            raw = f.read(3_000_001)
        if len(raw) > 3_000_000:
            raise ValueError("SIZE")
        profile = selected.REGISTRY[args.asset]
        api = None
        if args.share:
            report = decode(args.share.read_text(encoding="utf-8-sig"))
            api = comparison(profile, report, args.analysis_id)
        result = pages(profile, decode(raw.decode("utf-8-sig")), api)
        if args.share:
            result["comparison_id"] = args.analysis_id
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, ArithmeticError):
        parser.error("Invalid local pages, source binding or metadata")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if any(n["status"] == "EXTRACTED" for n in result["notes"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
