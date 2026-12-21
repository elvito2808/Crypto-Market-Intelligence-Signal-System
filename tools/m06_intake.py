"""Offline external envelope admission. Trust directory is controlled by the verifier."""
import hashlib
import json
from pathlib import Path
from tools.m05_replay import canonical, replay, ReplayLedger
from tools.m05_domains import require
from tools.m04_contract import _time


def digest(value):
    return hashlib.sha256(value).hexdigest()


def intake(bundle, config, ledger, now):
    """Only return an audit receipt. Never return actionable fields."""
    return _admit(bundle, config, ledger, now)[0]


def _admit(bundle, config, ledger, now):
    # Keep the replay result private until BOTH persistent markers succeed.
    receipt=dict(status='REJECTED',scenario_status='NO_SIGNAL',production_authorized=False,
                 checked_at=now)
    try:
        require(ledger is not None and Path(ledger).is_dir(),'PERSISTENCE_REQUIRED')
        markers=ReplayLedger(ledger)
        envelope=bundle['envelope']
        payload=envelope['payload']
        producer=envelope['key_id']
        record=config['producers'][producer]
        require(record['enabled'] is True and payload['producer']==producer,'REVOKED')
        key=bytes.fromhex(record['key_hex'])
        require(len(key)>=32 and record['asset']==bundle['request']['asset'],'SCOPE')
        nonce=payload['nonce']
        require(isinstance(nonce,str) and len(nonce)>=16,'NONCE')
        observations={r['id']:r for r in bundle['request']['observations']}
        manifest=payload['manifest']
        require(set(manifest)==set(observations)==set(bundle['bodies']) and manifest,'COVERAGE')
        for ref,row in manifest.items():
            body=bytes.fromhex(bundle['bodies'][ref])
            require(body and digest(body)==row['sha256'] and
                    row['locator']==observations[ref]['source_locator'],'BODY')
        require(_time(record['from'])<=_time(bundle['request']['as_of'])<=_time(now)
                <_time(payload['expires_at'])<=_time(record['until']),'KEY_TIME')
        benchmarks={(r['venue'],r['pair'],r['interval']):r for r in config.get('benchmarks',[])}
        result=replay(bundle['request'],bundle['plan'],envelope,trusted_keys={producer:key},
                      registry=config['registry'],ledger=markers,evaluation_as_of=now,
                      reference_venue=config['reference_venue'],benchmarks=benchmarks)
        # A duplicate nonce burns this authenticated request ID too. No release on either failure.
        markers.consume(canonical([producer,nonce]).hex())
        receipt.update(status='AUTHENTICATED',producer=producer,
                       digest=digest(canonical(payload)),request=result['request_id'],
                       research_status=result['replay_scenario_status'])
    except (ValueError,TypeError,LookupError,ArithmeticError,AttributeError,OSError,RecursionError):
        return receipt, None
    result.pop('offline_hypothesis', None)
    return receipt, result


if __name__=='__main__':
    import sys
    from tools.m05_public import utc
    trust=Path(sys.argv[1])
    packet=Path(sys.argv[2])
    report=intake(json.loads(packet.read_bytes()),json.loads((trust/'registry.json').read_bytes()),
                  trust/'ledger',utc())
    print(json.dumps(report))
    sys.exit(0 if report['status']=='AUTHENTICATED' else 1)
