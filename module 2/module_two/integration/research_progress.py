#!/usr/bin/python3
"""Read sealed per-run progress without changing a frozen campaign."""
import argparse
import json
from pathlib import Path


def progress(root):
    root = Path(root)
    plan = json.loads((root/'manifest.json').read_text())
    completed, active = [], []
    for run in plan['runs']:
        job = root/'runs'/run['run_id']
        seal = job/'execution.json'
        if seal.exists():
            record = json.loads(seal.read_text())
            completed.append(json.loads((job/record['result_path']).read_text()))
        elif job.exists():
            log = job/'stdout.log'
            lines = log.read_text().splitlines() if log.exists() else []
            active.append(dict(run_id=run['run_id'], last_event=lines[-1] if lines else None))
    return dict(campaign=str(root), planned=len(plan['runs']), completed=len(completed),
                valid=sum(r.get('valid_evidence') is True for r in completed),
                success=sum(r.get('success') is True for r in completed), active=active,
                issues=[dict(run_id=r['run_id'], invalid=r.get('invalid_reasons'), failure=r.get('failure_reasons'))
                        for r in completed if not r.get('success')])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaigns', nargs='+')
    args = parser.parse_args()
    for path in args.campaigns:
        print(json.dumps(progress(path), ensure_ascii=False))
