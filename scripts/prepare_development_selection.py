#!/usr/bin/python3
"""Create an explicit 24-case development view without changing any raw record."""
import argparse
import json
from pathlib import Path

from quality_localization_benchmark.campaign import collect_results
from retry_startup_failures import eligible_startup_retry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign', required=True);parser.add_argument('--retry-root', required=True)
    parser.add_argument('--output', required=True);args = parser.parse_args()
    root = Path(args.campaign).resolve(); output = Path(args.output).resolve()
    plan, records, partial = collect_results(root)
    if plan['phase'] != 'calibration' or len(records) != 24 or partial:
        raise ValueError('Complete 24-case development campaign required')
    retries = json.loads((Path(args.retry_root)/'retries.json').read_text())['runs']
    retry_map = {r['original_run_id']:Path(r['result_path']).parent for r in retries}
    selected = []
    for run in plan['runs']:
        original = root/'runs'/run['run_id']/'artifacts'; record = records[run['run_id']]
        source = original; role = 'original'
        if not record.get('valid_evidence'):
            log = (original/'launch.log').read_text() if (original/'launch.log').exists() else ''
            if not eligible_startup_retry(record,log) or run['run_id'] not in retry_map:
                raise ValueError('Unresolved development evidence; do not omit a difficult case: '+run['run_id'])
            source = retry_map[run['run_id']];record = json.loads((source/'result.json').read_text());role = 'one_startup_restart'
        if not record.get('valid_evidence') or not record.get('pose_metrics_valid'):
            raise ValueError('Development pose evidence remains insufficient: '+run['run_id'])
        selected.append(dict(case_id=run['run_id'],actual_run_id=record['run_id'],source=str(source),role=role,
                             original_source=str(original),algorithm_failure_retained=not record.get('success')))
    output.mkdir(parents=True,exist_ok=False)
    for entry in selected:
        destination = output/entry['case_id'];destination.mkdir()
        for source in Path(entry['source']).iterdir():
            if source.is_file() or source.name == 'bag':(destination/source.name).symlink_to(source.resolve(),target_is_directory=source.is_dir())
    (output/'selection.json').write_text(json.dumps(dict(policy='only pre-goal lifecycle startup faults may use one recorded restart; valid algorithm failures retained',
        raw_records_modified=False,cases=selected),indent=2)+'\n')
    print(json.dumps(dict(selected_cases=len(selected),output=str(output))))


if __name__ == '__main__':main()
