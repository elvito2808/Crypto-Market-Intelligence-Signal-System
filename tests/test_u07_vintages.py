"""Synthetic release/revision checks. No retrieval or secrets."""
from io import BytesIO
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import pytest

from tools import macro_vintages as mv

PATH = Path(__file__).parent / 'fixtures' / 'u07-cpi.json'
SERIES = 'CPIAUCSL'
PERIOD = '2024-01-01'
BEFORE = '2024-03-12T12:31:59Z'
AFTER = '2024-03-12T12:32:00Z'


@pytest.fixture
def packet():
    return json.loads(PATH.read_bytes())


def at(packet, cutoff=AFTER):
    return mv.select(packet, SERIES, PERIOD, cutoff)


@pytest.mark.parametrize('cutoff,value', [
    ('2024-01-31T12:00:00Z', None),
    ('2024-02-13T13:30:59Z', None),
    ('2024-02-13T13:31:00Z', '310.100'),
    ('2024-03-12T12:29:59Z', '310.100'),
    (BEFORE, '310.100'), (AFTER, '310.250'),
    ('2024-03-20T12:00:00Z', '310.250')])
def test_decisions(packet, cutoff, value):
    packet['response']['observations'].reverse()
    result = at(packet, cutoff)
    assert result.get('value') == value
    assert result['status'] == ('AVAILABLE' if value else 'NO_VINTAGE')
    assert result['production_authorized'] is False
    if value != '310.250':
        assert 'synthetic-revision' not in str(result) and '310.250' not in str(result)
    if value:
        assert result['available_at'] <= cutoff and 'realtime_end' not in result


@pytest.mark.parametrize('cutoff,state', [
    ('2024-02-14T05:59:59Z', 'INTRADAY_UNKNOWN'),
    ('2024-02-14T06:00:00Z', 'AVAILABLE'),
    ('2024-03-12T05:00:00Z', 'INTRADAY_UNKNOWN'),
    ('2024-03-13T04:59:59Z', 'INTRADAY_UNKNOWN'),
    ('2024-03-13T05:00:00Z', 'AVAILABLE')])
def test_chicago_day_and_dst(packet, cutoff, state):
    del packet['timings']
    result = at(packet, cutoff)
    assert result['status'] == state
    if state == 'AVAILABLE':
        assert result['time_basis'] == 'PRIOR_VINTAGE_DAY'
        assert 'available_at' not in result
    else:
        assert 'value' not in result


@pytest.mark.parametrize('field,value,reason', [
    ('series_id','DFF','SERIES'), ('schema','latest','SERIES'),
    ('retrieved_at','2024-03-01T12:00:00Z','ARCHIVE_TOO_EARLY')])
def test_wrong_packet(packet, field, value, reason):
    packet[field] = value
    with pytest.raises(ValueError, match=reason):
        at(packet)


@pytest.mark.parametrize('field,value,reason', [
    ('count',3,'PARTIAL_PAGE'), ('offset',1,'PARTIAL_PAGE'),
    ('output_type',4,'COVERAGE'), ('units','pch','COVERAGE'),
    ('realtime_start','2024-01-01','COVERAGE'), ('realtime_end','2024-02-01','COVERAGE')])
def test_incomplete(packet, field, value, reason):
    packet['response'][field] = value
    with pytest.raises(ValueError, match=reason):
        at(packet)


@pytest.mark.parametrize('field,value,reason', [
    ('series_id','DFF','TIMING_ID'), ('value','310.100','TIMING_VALUE'),
    ('published_at','2024-03-12T12:33:00Z','TIMING_ORDER'),
    ('available_at','2024-03-13T12:32:00Z','TIMING_ORDER'),
    ('evidence_id','','EVIDENCE_ID'), ('published_at','2024-03-12','UTC')])
def test_wrong_evidence(packet, field, value, reason):
    packet['timings'][1][field] = value
    with pytest.raises(ValueError, match=reason):
        at(packet)


def test_duplicate_time(packet):
    packet['timings'].append(packet['timings'][0])
    with pytest.raises(ValueError, match='TIMING_ID'):
        at(packet)


def test_gap_no_carry_forward(packet):
    packet['response']['observations'][0]['realtime_end'] = '2024-03-10'
    for cutoff in ('2024-03-11T12:00:00Z', BEFORE):
        assert at(packet, cutoff)['status'] == 'NO_VINTAGE'


def test_overlap(packet):
    packet['response']['observations'][0]['realtime_end'] = '2024-03-12'
    with pytest.raises(ValueError, match='OVERLAP'):
        at(packet)


@pytest.mark.parametrize('bad', ['NaN', 'Infinity', '-1', 310.25, True])
def test_bad_value(packet, bad):
    packet['response']['observations'][1]['value'] = packet['timings'][1]['value'] = bad
    with pytest.raises(ValueError, match='VALUE|CPI'):
        at(packet)


def test_missing_revision(packet):
    packet['response']['observations'][1]['value'] = packet['timings'][1]['value'] = '.'
    result = at(packet)
    assert result['status'] == 'MISSING_VALUE' and 'value' not in result


def test_no_other_period(packet):
    assert mv.select(packet, SERIES, '2023-12-01', AFTER)['status'] == 'NO_VINTAGE'


def test_cli(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['macro_vintages', str(PATH), SERIES, PERIOD, BEFORE])
    assert mv.main() == 0
    assert json.loads(capsys.readouterr().out)['value'] == '310.100'


def test_fredapi_date_filter_cannot_establish_intraday_availability(packet, monkeypatch):
    fredapi = pytest.importorskip('fredapi')
    import fredapi.fred as module
    assert fredapi.__version__ == '0.5.2'
    root = ET.Element('observations')
    for row in packet['response']['observations']:
        ET.SubElement(root, 'observation', row)
    def fixture(url):
        assert 'series_id=CPIAUCSL' in url and 'api_key=fixture' in url
        return BytesIO(ET.tostring(root))
    monkeypatch.setattr(module, 'urlopen', fixture)
    fred = fredapi.Fred(api_key='fixture')
    rows = fred.get_series_as_of_date(SERIES, '2024-03-12 07:00:00')
    assert list(rows['value']) == [310.1, 310.25]
    assert 'realtime_end' not in rows.columns
    assert at(packet, '2024-03-12T13:00:00Z')['value'] == '310.250'
    assert at(packet, '2024-03-12T12:00:00Z')['value'] == '310.100'


def test_preserve_exact_scalar(packet):
    value = '310.250000000000000001'
    packet['response']['observations'][1]['value'] = packet['timings'][1]['value'] = value
    assert at(packet)['value'] == value


def test_cli_unavailable(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['macro_vintages', str(PATH), SERIES, PERIOD, '2024-02-01T10:00:00Z'])
    assert mv.main() == 1
    assert 'value' not in json.loads(capsys.readouterr().out)


def test_cli_invalid(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['macro_vintages', str(PATH), SERIES, PERIOD, '2024-02-01'])
    with pytest.raises(SystemExit) as exc:
        mv.main()
    assert exc.value.code == 2 and not capsys.readouterr().out


def test_negative_rate_is_not_a_cpi_level(packet):
    packet['series_id'] = 'DFF'
    del packet['timings']
    packet['response']['observations'][1]['value'] = '-0.1'
    assert mv.select(packet, 'DFF', PERIOD, '2024-03-14T10:00:00Z')['value'] == '-0.1'


def test_official_calendar_is_schedule_only():
    from tools.domain_sources import events
    ics = 'BEGIN:VEVENT\nDTSTART;TZID=America/New_York:20240312T083000\nSUMMARY:CPI\nEND:VEVENT'
    assert events(ics, mv.utc('2024-03-11T00:00:00Z').timestamp()) == [('2024-03-12T12:30:00Z', 'CPI')]


def test_fomc_day_has_no_intraday_evidence():
    from tools.domain_sources import parse
    output = []
    parse('fomc', '2024 FOMC Meetings March 19-20', {'symbol':'BTC'},
          '2024-03-12T12:00:00Z', lambda *args: output.append(args[3]), {})
    assert 'exact time unknown' in output[0]['upcoming'][0][1]
