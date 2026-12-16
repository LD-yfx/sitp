#!/usr/bin/python3
"""Require a successful raw-pose metric recomputation for every selected run."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--report', type=Path, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--relative-report-base', type=Path, default=Path('.'))
    parser.add_argument('--restored-root', type=Path,
                        help='Root created by restore_history.sh for the original evidence paths')
    args = parser.parse_args()
    if args.restored_root:
        config = Path(__file__).resolve().parents[1] / 'relocation_paths.json'
        original_root = Path(json.loads(config.read_text())['project_root'])

    checks = {}
    for name in args.report:
        data = json.loads(name.read_text())
        if data['mismatches']:
            raise ValueError(f'Recomputation has mismatches: {name}')
        for row in data['records']:
            path = (args.relative_report_base / row['path']).resolve()
            checks[path] = row

    with args.index.open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    missing, failed = [], []
    for row in rows:
        path = Path(row['evidence_path']) / 'result.json'
        # Relocate the exact recorded path before resolving current checkout aliases.
        if args.restored_root:
            path = args.restored_root / path.relative_to(original_root)
        record = checks.get(path.resolve())
        if record is None:
            missing.append(str(path))
        elif record['status'] != 'matched':
            failed.append(record)
    report = dict(expected_selected_runs=len(rows), matched=len(rows) - len(missing) - len(failed),
                  missing=missing, mismatches=failed, source_reports=list(map(str, args.report)),
                  passed=not missing and not failed,
                  policy='Captured mission bounds, fixed frames, source-time pose matching; '
                         'position/yaw RMSE and P95 tolerance1e-8; no fitted alignment')
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
