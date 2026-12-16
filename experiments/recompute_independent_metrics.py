#!/usr/bin/python3
"""Recompute saved localization metrics from original poses and quality CSV.

No simulator, fitted alignment, noise proxy, or navigation execution is involved.
This verifies the offline metric calculation, not the already-recorded architecture.
"""
import argparse
import csv
import json
from pathlib import Path

from quality_localization_benchmark.evaluation import evaluate_episode
from recorded_interval import episode_interval


def jsonl(path):return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', required=True); parser.add_argument('--output', required=True)
    args = parser.parse_args(); records = []
    for path in sorted(Path(args.data_root).rglob('result.json')):
        directory = path.parent
        if not (directory/'manifest.json').exists() or not (directory/'truth.jsonl').exists():continue
        saved = json.loads(path.read_text()); manifest = json.loads((directory/'manifest.json').read_text())
        legs = saved.get('leg_actions') or []
        if not legs or saved.get('mission_seconds') is None:
            records.append(dict(path=str(path), status='unavailable_no_mission_interval'));continue
        start,end,bounds_source=episode_interval(saved,directory)
        with (directory/'module_one.csv').open(newline='') as stream:quality = list(csv.DictReader(stream))
        metadata = dict(manifest, mission_start=start, mission_end=end, goal=manifest['planned_waypoints'][-1],
                        action_status=4 if len(legs) == len(manifest['planned_waypoints']) and
                            all(r['action_status'] == 4 and not r['timeout'] for r in legs) else 0,
                        collision_count=saved['collision_count'], wall_seconds=saved.get('wall_seconds'))
        result = evaluate_episode(metadata, jsonl(directory/'estimates.jsonl'), jsonl(directory/'truth.jsonl'), quality)
        differences = {}
        for category, keys in [('position_error', ('rmse_m', 'p95_m')), ('yaw_error', ('rmse_deg', 'p95_deg'))]:
            for key in keys:
                a,b = saved[category][key], result[category][key]
                differences[category+'.'+key] = abs(a-b) if a is not None and b is not None else None
        passed = bool(differences and all(v is not None and v < 1.e-8 for v in differences.values()))
        records.append(dict(path=str(path), status='matched' if passed else 'metric_mismatch', differences=differences, mission_interval=[start,end], bounds_source=bounds_source))
    output = Path(args.output)
    with output.open('x') as stream:json.dump(dict(records=records,matched=sum(r['status'] == 'matched' for r in records),
        mismatches=sum(r['status'] == 'metric_mismatch' for r in records),source='independent pose records only'), stream, indent=2);stream.write('\n')
    print(json.dumps(dict(output=str(output), checked=len(records), mismatches=sum(r['status'] == 'metric_mismatch' for r in records))))


if __name__ == '__main__':main()
