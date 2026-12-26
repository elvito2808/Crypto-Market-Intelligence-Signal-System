"""Synthetic issuer and wire fixtures only. No provider requests."""
import json
import socket
import sys
import pytest

from tools import source_review as sr, contracts, analyze, current, recorder
from test_current import live, at
import local

SOL = sr.selected.REGISTRY["SOL"]
WHEN = "2027-01-02T00:00:00Z"
BODY = f"<p>Solana will unlock 1,000 SOL on {WHEN}. The community pool is the recipient of this vesting allocation.</p>"
API = dict(amount="1000.000", unit="SOL", upcoming=[[WHEN, "unlock"]])


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args):
        pytest.fail("unexpected network")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def doc(**changes):
    return dict(dict(ref="news/release#0", title="Solana vesting", issuer=True, html=BODY,
                     published=at(-120), updated=at(-60), retrieved_at=at()), **changes)


def page():
    return dict(html=BODY, metadata=dict(sourceURL="https://solana.com/news/demo", statusCode=200),
                published=at(-120), updated=at(-60), retrieved_at=at())


def test_unavailable_and_limits(monkeypatch):
    monkeypatch.setitem(sys.modules, "trafilatura", None)
    assert sr.extract(BODY)[1] == "EXTRACTOR_UNAVAILABLE"
    assert sr.extract(None)[1] == "NO_BODY"
    assert sr.extract("x"*(sr.MAX_HTML+1))[1] == "TOO_LARGE"
    batch = sr.summarize(SOL, [doc()]*9)
    assert batch["truncated"] and len(batch["notes"]) == 8


@pytest.mark.parametrize("url", ["http://solana.com/x", "https://solana.com.evil.test/",
                                  "https://evil@solana.com/", "https://github.com/x", "file:///x"])
def test_origin_check(url):
    row = page()
    row["metadata"]["url"] = url
    with pytest.raises(ValueError):
        sr.pages(SOL, [row])


@pytest.mark.parametrize("which,expected", [
    ({}, "MATCH"), (dict(amount="1001"), "CONFLICT"), (dict(unit="ETH"), "CONFLICT"),
    (dict(upcoming=[[at(), "unlock"]]), "CONFLICT"), (dict(upcoming=[]), "NO_API_MATCH")
])
def test_api_comparison(which, expected):
    pytest.importorskip("trafilatura")
    api = dict(API, **which)
    before = json.dumps(api)
    result = sr.summarize(SOL, [doc()], api)
    note, = result["notes"]
    assert result["cmc_id"] == 5426 and result["asset"] == "SOL-USDT"
    assert (note["unit"], note["amount"], note["event_at"]) == ("SOL", "1000", WHEN)
    assert note["supply_check"] == expected
    assert (note["published"], note["updated"], note["retrieved_at"]) == (at(-120), at(-60), at())
    assert json.dumps(api) == before


@pytest.mark.parametrize("changes,expected", [
    (dict(html=BODY.replace(" SOL ", " ETH ")), "UNIT_OR_AMOUNT_MISMATCH"),
    (dict(html=BODY.replace(WHEN, "next week")), "AMBIGUOUS_OR_INCOMPLETE"),
    (dict(html=BODY.replace("will", "will not")), "AMBIGUOUS_OR_INCOMPLETE"),
    (dict(html=BODY.replace("01-02", "02-31")), "INVALID_EVENT_TIME"),
    (dict(published=None), "MISSING_PUBLICATION")
])
def test_ambiguous(changes, expected):
    pytest.importorskip("trafilatura")
    assert sr.summarize(SOL, [doc(**changes)], API)["notes"][0]["supply_check"] == expected


def test_reprints():
    pytest.importorskip("trafilatura")
    rows = [doc(), doc(ref="news/wire#0", issuer=False),
            doc(ref="news/secondary#0", issuer=False, html=BODY.replace("community", "ecosystem")),
            doc(ref="news/wire#1", issuer=False, title="Solar SOLAR token launch")]
    notes = sr.summarize(SOL, rows, API)["notes"]
    assert [n["status"] for n in notes] == ["EXTRACTED", "DUPLICATE", "DUPLICATE", "UNBOUND_ASSET"]
    assert notes[1]["duplicate_of"] == notes[2]["duplicate_of"] == notes[0]["ref"]


def test_cli_firecrawl_html(tmp_path, monkeypatch, capsys):
    pytest.importorskip("trafilatura")
    row = page()
    row["html"] = "<html><body><script>PRIVATE</script><article>"+BODY+"</article></body></html>"
    path = tmp_path/"data.json"
    path.write_text(json.dumps([row]))
    monkeypatch.setattr(sys, "argv", ["source_review", "--asset", "SOL", "--file", str(path)])
    assert sr.main() == 0
    text = capsys.readouterr().out
    assert "PRIVATE" not in text and "https" not in text and "community" not in text
    assert json.loads(text)["notes"][0]["supply_check"] == "NO_API_MATCH"


def test_invalid_time():
    assert sr.summarize(SOL, [doc(updated=at(1))])["notes"][0]["status"] == "INVALID_TIME"


def test_feed_to_share(live, tmp_path, monkeypatch):
    pytest.importorskip("trafilatura")
    from jsonschema import Draft202012Validator
    fetch = current.fetch

    def adapter(urls):
        records, data = fetch(urls)
        if "release" in urls:
            xml = f"""<feed><entry><title>Solana unlock</title><published>{at(-60)}</published>
                <content><![CDATA[{BODY}]]></content></entry></feed>"""
            data["release"] = current.adaptive.rss(xml.encode())
        return records, data

    monkeypatch.setattr(current, "fetch", adapter)
    report = analyze.analyze("SOL")
    note = report["source_review"]["notes"][0]
    assert note["event_at"] == WHEN and "supply" in note["topics"]
    assert report["production_authorized"] is False
    recorder.record(report, tmp_path, "evaluation")
    output = tmp_path/"share.json"
    local.export(tmp_path/"evaluation", output)
    data = json.loads(output.read_text())
    assert Draft202012Validator(contracts.SHARE).is_valid(data)
    assert data["samples"][0]["source_review"]["notes"][0] == note
    assert "community pool" not in output.read_text() and "https://" not in output.read_text()


def test_saved_comparison(tmp_path, monkeypatch, capsys):
    pytest.importorskip("trafilatura")
    key = "CMISS-112233aabbcc"
    report = dict(analysis_id=key, asset="SOL-USDT", scenario_status="NO_SIGNAL",
                  production_authorized=False, calculations={"fundamental/unlocks": dict(API, token="PRIVATE")})
    from tools import m07
    recorder.write(tmp_path/(key+".json.gz"), dict(analysis=report, protocol=m07.PROTOCOL,
                   recorded_at=at(), split="evaluation"))
    share = tmp_path/"export.json"
    local.export(tmp_path, share)
    capsys.readouterr()
    assert "PRIVATE" not in share.read_text()
    raw = json.loads(share.read_text())
    for bad_key, bad_profile in [(key, sr.selected.REGISTRY["ETH"]), ("other", SOL)]:
        with pytest.raises(ValueError):
            sr.comparison(bad_profile, raw, bad_key)
    pages = tmp_path/"pages.json"
    pages.write_text(json.dumps([page()]))
    before = share.read_bytes()
    monkeypatch.setattr(sys, "argv", ["source_review", "--asset", "SOL", "--file", str(pages),
                                      "--share", str(share), "--analysis-id", key])
    assert sr.main() == 0
    data = json.loads(capsys.readouterr().out)
    assert data["comparison_id"] == key and data["notes"][0]["supply_check"] == "MATCH"
    assert share.read_bytes() == before


def test_extraction_failure(monkeypatch):
    lib = pytest.importorskip("trafilatura")

    def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE")

    monkeypatch.setattr(lib, "extract", fail)
    note = sr.summarize(SOL, [doc()])["notes"][0]
    assert note["status"] == "EXTRACTION_FAILED" and "PRIVATE" not in json.dumps(note)


def test_repository_binding():
    profile = sr.selected.REGISTRY["ARB"]
    assert sr.issuer_url(profile, "https://github.com/OffchainLabs/nitro/releases/tag/v1")
    assert not sr.issuer_url(profile, "https://github.com/other/nitro/releases/tag/v1")
    assert not sr.issuer_url(profile, "https://github.com/OffchainLabs/nitro/releases/../../other")


def test_unknown_date_and_private_metadata():
    pytest.importorskip("trafilatura")
    row = page()
    row.pop("published")
    row["metadata"]["date"] = at(-100)
    row["metadata"]["title"] = "PRIVATE"
    data = sr.pages(SOL, [row])
    note, = data["notes"]
    assert note["published"] is None and note["updated"] == at(-60)
    assert note["supply_check"] == "MISSING_PUBLICATION"
    assert "PRIVATE" not in json.dumps(data)
