#!/usr/bin/python3
"""Require a successful raw-pose metric recomputation for every selected run."""
import argparse
import csv
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--index',required=True)
    p.add_argument('--report',action='append',required=True);p.add_argument('--output',required=True)
    p.add_argument('--relative-report-base',default='.')
    args=p.parse_args();base=Path(args.relative_report_base);checks={}
    for name in args.report:
        data=json.loads(Path(name).read_text())
        if data['mismatches']:raise ValueError('Recomputation has mismatches: '+name)
        for row in data['records']:
            path=Path(row['path']);path=path if path.is_absolute() else base/path
            checks[str(path.resolve())]=row
    rows=list(csv.DictReader(Path(args.index).open()));missing=[];failed=[]
    for row in rows:
        path=str((Path(row['evidence_path'])/'result.json').resolve());record=checks.get(path)
        if record is None:missing.append(path)
        elif record['status']!='matched':failed.append(record)
    report=dict(expected_selected_runs=len(rows),matched=len(rows)-len(missing)-len(failed),missing=missing,mismatches=failed,
        source_reports=args.report,passed=not missing and not failed,
        policy='Captured mission bounds, fixed frames, source-time pose matching; position/yaw RMSE and P95 tolerance1e-8; no fitted alignment')
    with Path(args.output).open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps(report))
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':main()
