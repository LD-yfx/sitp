#!/usr/bin/python3
"""One explicit restart for a lifecycle configuration failure before navigation.

Protocol section 8 permits infrastructure retries. Algorithm outcomes, collisions,
localization losses during navigation and mission timeouts are never retried here.
Original records and seals remain unchanged; first-attempt statistics stay available.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from quality_localization_benchmark.campaign import collect_results, load_campaign


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def eligible_startup_retry(result, launch_log):
    return (result.get('valid_evidence') is False and not result.get('leg_actions') and
            'startup_timeout_no_independent_navigation_chain' in (result.get('exception') or '') and
            any(stage in launch_log for stage in ('Configuring map_server', 'Configuring controller_server')) and
            'Activating bt_navigator' not in launch_log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign', required=True); parser.add_argument('--output', required=True)
    parser.add_argument('--prior-retries', action='append', default=[])
    args = parser.parse_args(); root = Path(args.campaign).resolve(); output = Path(args.output).resolve()
    plan, records, partial = collect_results(root)
    if len(records) != len(plan['runs']) or partial:raise ValueError('Complete original campaign first')
    load_campaign(root, verify_artifacts=True)
    output.mkdir(parents=True, exist_ok=False)
    previous = {record['original_run_id'] for directory in args.prior_retries
                for record in json.loads((Path(directory)/'retries.json').read_text())['runs']}
    selected = []
    for run in plan['runs']:
        result = records[run['run_id']]; job = root/'runs'/run['run_id']
        log = job/'artifacts/launch.log'
        text = log.read_text() if log.exists() else ''
        eligible = eligible_startup_retry(result, text)
        if not eligible or run['run_id'] in previous:continue
        request = json.loads((job/'request.json').read_text()); command = request['command'].copy()
        identifier = run['run_id']+'__startup_retry1'; destination = output/identifier
        command[command.index('--output')+1] = str(destination)
        command[command.index('--run-id')+1] = identifier
        selected.append(dict(original_run_id=run['run_id'], retry_run_id=identifier, command=command,
            reason='Lifecycle startup stopped before bt_navigator activation and before any goal; one unchanged-condition restart',
            original_result_sha256=digest(job/'artifacts/result.json')))
    (output/'retry_plan.json').write_text(json.dumps(dict(protocol_basis='research protocol section 8',
        maximum_retries_per_eligible_startup=1, test_parameters_unchanged=True, originals_retained=True,
        first_attempt_statistics_required=True, runs=selected), indent=2)+'\n')
    sealed = []
    for retry in selected:
        with (output/(retry['retry_run_id']+'.stdout.log')).open('x') as stream:
            code = subprocess.run(retry['command'], stdout=stream, stderr=subprocess.STDOUT).returncode
        path = output/retry['retry_run_id']/'result.json'
        sealed.append(dict(retry, returncode=code, result_path=str(path),
                           result_sha256=digest(path) if path.exists() else None,
                           sidecars_sha256={p.name:digest(p) for p in path.parent.iterdir()
                               if p.is_file() and p.suffix in ('.json', '.jsonl', '.csv')} if path.exists() else {}))
        print(json.dumps(dict(retry_run_id=retry['retry_run_id'], returncode=code)), flush=True)
    (output/'retries.json').write_text(json.dumps(dict(runs=sealed), indent=2)+'\n')


if __name__ == '__main__':main()
