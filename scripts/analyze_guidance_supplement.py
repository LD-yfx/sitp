#!/usr/bin/python3
"""Report development-only branch orientation, recovery and all retry attempts."""
import argparse
from pathlib import Path
from analyze_guidance import digest, read, records, trial, write_rows


def side(points):
    # This check is specific to the symmetric axis of the development fixtures.
    # It never provides inputs to navigation or to the held-out test analysis.
    for (x, y), (u, v) in zip(points, points[1:]):
        if x != u and min(x, u) <= 0 <= max(x, u):
            return 'north' if y+(v-y)*x/(x-u) > 0 else 'south'
    return None


def summarize(root):
    rows = []
    for name, world, condition, seed, mode, extra in read(root/'design.json')['jobs']:
        if not (root/name/'result.json').exists():
            rows.append(dict(run_id=name, world=world, condition=condition, seed=seed,
                             mode=mode, valid=False, selected=False, exception='interrupted_no_result',
                             manifest_sha256=digest(root/name/'manifest.json')))
            name += '_recovery'
        dirs = [root/name, *sorted(root.glob(name+'_retry[12]'))]
        for directory in dirs:
            row = trial(directory)
            row['selected'] = directory == dirs[-1]
            result = read(directory/'result.json')
            if extra:
                s = result['dynamic_summary'] or {}
                row.update(sequence_completed=s.get('sequence_completed'),
                           event_timing_valid=s.get('event_timing_valid'),
                           recovery_delay_s=(s.get('recovery') or {}).get('motion_confirmed_delay_sec'))
            else:
                truth = list(records(directory/'truth.jsonl'))
                plans = list(records(directory/'plans.jsonl'))
                for i, leg in enumerate(result['leg_actions']):
                    start, end = leg['mission_start'], leg['mission_end']
                    row[f'side_{i}'] = side([(p['x'], p['y']) for p in truth if start <= p['t'] <= end])
                    first = next((p for p in plans if start <= p['t'] <= end and p['frame'] == 'map'
                                  and len(p['points']) > 1), None)
                    if first:
                        row[f'plan_side_{i}'] = side([p[:2] for p in first['points']])
            rows.append(row)
    return rows


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    write_rows(args.output, summarize(args.root))
