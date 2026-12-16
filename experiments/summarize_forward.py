#!/usr/bin/env python3
"""Export trial-level forward planning evidence. Preserve failures and abstentions."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def row(directory):
    result_path = directory/'result.json'
    manifest = json.loads((directory/'manifest.json').read_text())
    args = manifest['arguments']
    method = args.get('forward_mode', 'online')
    if args.get('survey_via'):
        method = 'survey'
    elif args['method'] == 'geometric':
        method = 'geometric'
    record = dict(run_id=manifest['run_id'], map=manifest['map_id'], condition=manifest['condition'],
                  seed=manifest['seed'], method=method, via_y=(args.get('survey_via') or [None, None])[1],
                  valid=False, success=False)
    if not result_path.is_file():
        record['problem'] = 'missing result'
        return record
    r = json.loads(result_path.read_text())
    if r['run_id'] != manifest['run_id']:
        raise ValueError('result and manifest disagree')
    record.update(valid=r['valid_evidence'], success=r['success'], rmse_m=r['position_error']['rmse_m'],
                  p95_m=r['position_error']['p95_m'], length_m=r['truth_path_length_m'],
                  affected_scans=r['sensor_fault_counter_delta']['faulted_scans'],
                  affected_images=r['sensor_fault_counter_delta']['faulted_images'],
                  duration_s=r['mission_seconds'], collisions=r['collision_count'],
                  problem=' | '.join(r['invalid_reasons']+r['failure_reasons']),
                  result_sha256=hashlib.sha256(result_path.read_bytes()).hexdigest())
    forecast = r.get('forecast', {})
    receipts = forecast.get('receipts', [])
    if method == 'survey':
        return record
    for i, leg in enumerate(r['leg_actions']):
        direction = ['outbound', 'return'][i]
        route = forecast['routes'][i]
        record[direction+'_planned'] = (route['first_plan'] or {}).get('branch')
        record[direction+'_actual'] = (route['actual'] or {}).get('branch')
        record[direction+'_branch_rmse_m'] = route['branch_rmse_m']
        for key, value in route.get('pre_goal_support', {}).items():
            record[f'{direction}_plan_{key}'] = value
        if method in ('geometric', 'online'):
            continue
        receipt = receipts[i]
        if (not receipt['layer'].startswith(f'forecast/{method}/{direction}/') or
                not receipt['source'] <= receipt['applied'] <= leg['mission_start'] or
                receipt['received'] > leg['mission_start']):
            raise ValueError('no causal forecast receipt for '+record['run_id'])
        record[direction+'_decision'] = receipt['layer'].split('/')[-1]
        record[direction+'_lead_s'] = leg['mission_start']-receipt['applied']
        for side, metrics in receipt['branches'].items():
            for key, value in metrics.items():
                record[f'{direction}_{side}_{key}'] = value
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directories', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rows = [row(path) for path in args.directories]
    if len({r['run_id'] for r in rows}) != len(rows):
        parser.error('run IDs must be unique')
    keys = dict.fromkeys(k for r in rows for k in r)
    with args.output.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=keys, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
