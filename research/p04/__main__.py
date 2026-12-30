"""Guarded development and validation replay. Final holdout has no entry point."""
import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import subprocess

from research.p03.engine import ROOT, P02_MANIFEST
from . import data, metrics, replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT) or ROOT.is_relative_to(output):
        parser.error('OUTPUT_MUST_BE_OUTSIDE_REPO')
    revision = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if subprocess.check_output(['git','status','--porcelain','--untracked-files=all','--',
                               'research','tests','tools/selected.py',
                               'docs/v2/p01-strategy-cards.md','docs/v2/p01-evaluation-protocol.md',
                               'docs/v2/p04-replay-plan.md'],cwd=ROOT):
        parser.error('DIRTY_REPLAY_SOURCE')
    output.mkdir()
    dev = replay.phase_run(args.dataset,args.archive,'development',output/'development')
    chosen, reasons = metrics.select({k:v['base'] for k,v in dev['portfolios'].items()})
    meaning = dict(return_definition='net marked midnight equity change',trade_count='resolved exits',
                   drawdown='30m marked net-liquidation equity path',comparators='registered fixed rules',
                   sensitivities='vary costs or latency independently around base')
    provenance = dict(schema='cmiss-p04-02-v1',revision=revision, archive_sha256=data.ARCHIVE,
                      manifest_sha256=P02_MANIFEST,production_authorized=False,
                      generated_at=datetime.now(timezone.utc).isoformat(),
                      specification_hashes={name:hashlib.sha256((ROOT/'docs/v2'/name).read_bytes()).hexdigest()
                       for name in ('p01-strategy-cards.md','p01-evaluation-protocol.md','p04-replay-plan.md')},
                      partitions={name:vars(data.partition(name)) for name in ('development','validation')},
                      final_holdout='DENIED',metric_definitions=meaning)
    replay.write_json(output/'selection.json',provenance | dict(choices=chosen,rejected=reasons))
    replay.write_json(output/'development.json',dev)
    print('development selection frozen',chosen,flush=True)
    val = replay.phase_run(args.dataset,args.archive,'validation',output/'validation',chosen)
    result = metrics.validate(chosen,{k:v['base'] for k,v in val['portfolios'].items()})
    replay.write_json(output/'validation.json',val)
    replay.write_json(output/'results.json',provenance | dict(development=chosen,
                                                           rejected=reasons,validation=result))
    files = sorted(path for path in output.rglob('*') if path.is_file())
    artifacts = {}
    for path in files:
        with path.open('rb') as stream:
            artifacts[str(path.relative_to(output))] = hashlib.file_digest(stream,'sha256').hexdigest()
    replay.write_json(output/'manifest.json',provenance | dict(artifacts=artifacts))
    print('validation sealed',result,flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
