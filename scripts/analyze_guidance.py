#!/usr/bin/python3
"""Audit paired runs and compare against all baselines, preserving every attempt."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import itertools
import json
from pathlib import Path
import shutil

import numpy as np

FIELDS = ('rmse_m', 'p95_m', 'distance_m', 'duration_s')
METHODS = ('geometric', 'online', 'auto_map', 'auto_live', 'auto')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(path):
    if path.exists():
        with path.open() as stream:
            yield from map(json.loads, stream)


def mean(values):
    raw = [x for x in values if x is not None]
    return float(np.mean(raw)) if raw else None


def temporal(directory, interval, receipts):
    diagnoses = [r for r in records(directory/'diagnostics.jsonl')
                 if r['name'] == 'quality_navigation/cost_mapping'
                 and interval[0] <= r['t'] <= interval[1]]
    counts = Counter(r['values'].get('decision', r['message']) for r in diagnoses)
    errors = list(records(directory/'error_rows.jsonl'))
    times = np.array([r['t'] for r in errors])
    values = np.array([r['error_position_m'] for r in errors])
    diffs, conflicts = [], []
    for r in diagnoses:
        v = r['values']
        candidates = json.loads(v.get('candidates', '[]'))
        conflicts.extend(row['history_conflicts'] for row in candidates)
        f = json.loads(v.get('future_max_m', '[]'))
        if not f or not len(times) or r['t']+3 > times[-1] or r['t'] < times[0]:
            continue
        a, b, c, d = times.searchsorted(r['t']+np.arange(4), side='right')
        if min(b-a, c-b, d-c) < 20 or np.diff(times[a-1:d]).max(initial=0) > .2:
            continue
        diffs.append(np.abs(np.array(f)-[values[a:i].max() for i in (b, c, d)]))
    decisions = {}
    by_source = {round(r['t'], 6): r['values'] for r in diagnoses}
    for i, receipt in enumerate(receipts):
        v = by_source.get(round(receipt['source'], 6), {})
        if v.get('selected', 'None') != 'None':
            decisions[f'recommended_{i}'] = int(v['selected'])
        decisions[f'decision_{i}'] = v.get('decision')
        decisions[f'apply_latency_s_{i}'] = receipt['applied']-receipt['source']
        branches = list(receipt['branches'].values())
        decisions[f'mean_cost_range_{i}'] = float(np.ptp([b['quality_mean'] for b in branches])) if branches else 0.
    return dict(**decisions, frames=len(diagnoses), risk_switches=counts['risk_change'],
                obstacle_switches=counts['obstacle'], blocked_frames=counts['blocked'],
                stale_frames=sum(v for k, v in counts.items() if 'stale' in k),
                max_conflicts=max(conflicts, default=0), future_samples=len(diffs),
                **{f'mae_{i+1}s_m': float(v) if v is not None else None for i, v in
                   enumerate(np.mean(diffs, axis=0) if diffs else [None]*3)})


def trial(directory):
    m, r = [read(directory/name) for name in ('manifest.json', 'result.json')]
    a = m['arguments']
    mode = 'geometric' if m['method'] == 'geometric' else a['forward_mode']
    if r['run_id'] != m['run_id'] or r['run_id'] != directory.name:
        raise ValueError('run identity mismatch')
    data = dict(run_id=r['run_id'], world=m['map_id'], condition=m['condition'], seed=m['seed'],
                mode=mode, valid=r['valid_evidence'], success=r['success'],
                collision_count=r['collision_count'], rmse_m=r['position_error']['rmse_m'],
                p95_m=r['position_error']['p95_m'], distance_m=r['truth_path_length_m'],
                duration_s=r['mission_seconds'], failures='|'.join(r['failure_reasons']+r['invalid_reasons']),
                exception=r.get('exception'), result_sha256=digest(directory/'result.json'),
                manifest_sha256=digest(directory/'manifest.json'))
    if all(t is not None for t in r['mission_interval']):
        data.update(temporal(directory, r['mission_interval'], r.get('forecast', {}).get('receipts', [])))
    forecast = r.get('forecast', {})
    data['receipts'] = len(forecast.get('receipts', []))
    for i, leg in enumerate(forecast.get('routes', [])):
        for name in ('first_plan', 'actual'):
            match = leg.get(name) or {}
            data[f'{name}_{i}'] = match.get('route')
        for name, value in leg.get('pre_goal_support', {}).items():
            data[f'{name}_{i}'] = value
    return data


def compare(pairs, metric):
    blocks = defaultdict(list)
    for a, b in pairs:
        blocks[a['world'], a['seed']].append(a[metric]-b[metric])
    if not blocks:
        return None
    # Keep all conditions of a map/seed together. CIs conditional on the sampled maps.
    x = np.array([np.mean(group) for group in blocks.values()])
    rng = np.random.default_rng(742)
    boot = rng.choice(x, size=(10000, len(x))).mean(1)
    signs = np.array(list(itertools.product((-1, 1), repeat=len(x))))
    p = np.mean(np.abs(signs@x) >= abs(x.sum())-1e-12)
    return dict(pairs=len(pairs), blocks=len(x), delta=float(x.mean()),
                ci95=np.percentile(boot, [2.5, 97.5]).tolist(), sign_flip_p=float(p))


def summarize(rows):
    stats = {}
    for mode in METHODS:
        group = [row for row in rows if row['mode'] == mode]
        valid = [r for r in group if r['valid']]
        successful = [r for r in valid if r['success']]
        routes = [(r.get(f'first_plan_{i}'), r.get(f'actual_{i}')) for r in successful for i in range(2)]
        planned = [(r.get(f'recommended_{i}'), r.get(f'first_plan_{i}')) for r in successful for i in range(2)]
        stats[mode] = dict(matched_recommendations=sum(None not in pair for pair in planned),
                           plan_agreed=sum(a == b and a is not None for a, b in planned),
                           requested=len(group), valid=len(valid), success=len(successful),
                           collisions=sum(r['collision_count'] or 0 for r in valid),
                           recognized=sum(None not in pair for pair in routes),
                           followed=sum(a == b and a is not None for a, b in routes),
                           actual_route_0=sum(b == 0 for a, b in routes),
                           **{k: mean(r.get(k) for r in successful) for k in
                              (*FIELDS, 'mae_1s_m', 'mae_2s_m', 'mae_3s_m')})
    return stats


def write_rows(dest, rows):
    with dest.open('w', newline='') as stream:
        out = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        out.writeheader()
        out.writerows(rows)


def analyze(root, output):
    output.mkdir(parents=True, exist_ok=True)
    design = read(root/'design.json')
    for name, fingerprint in read(root/'frozen.json').items():
        if digest(root/(name+'.json')) != fingerprint:
            raise ValueError('changed '+name)
        shutil.copyfile(root/(name+'.json'), output/(name+'.json'))
    shutil.copyfile(root/'frozen.json', output/'frozen.json')
    attempts, selected = [], {}
    for name, world, condition, seed, mode, extra in design['survey']+design['matrix']:
        dirs = [root/name, *sorted(root.glob(name+'_retry[12]'))]
        for directory in dirs:
            row = trial(directory)
            if (world, condition, seed, mode) != tuple(row[k] for k in ('world', 'condition', 'seed', 'mode')):
                raise ValueError('design mismatch '+name)
            if mode == 'auto' and digest(directory/'survey.json') != digest(root/(world+'.json')):
                raise ValueError('prior mismatch')
            if mode.startswith('auto') and row['success'] and row['receipts'] != 2:
                raise ValueError('missing application evidence')
            row.update(stage='survey' if extra else 'test', selected=directory == dirs[-1])
            attempts.append(row)
            if directory != dirs[-1]:
                r = read(directory/'result.json')
                if r['valid_evidence'] or r['leg_actions'] or any(t is not None for t in r['mission_interval']):
                    raise ValueError('ineligible retry')
        if not extra:
            selected[world, condition, seed, mode] = row
    rows = list(selected.values())
    if len(rows) != len(design['matrix']):
        raise ValueError('duplicate design')
    write_rows(output/'trials.csv', attempts)
    comparisons = {}
    for mode in METHODS[:-1]:
        pairs = []
        for (world, condition, seed, m), row in selected.items():
            if m != mode:
                continue
            new = selected[world, condition, seed, 'auto']
            if all(r['valid'] and r['success'] for r in (new, row)):
                pairs.append((new, row))
        comparisons[mode] = {key: compare(pairs, key) for key in FIELDS}
        comparisons[mode]['changed_legs'] = sum(a.get(k) != b.get(k) and None not in (a.get(k), b.get(k))
            for a, b in pairs for k in ('actual_0', 'actual_1'))
    result = dict(attempts=len(attempts), tests=len(rows), by_method=summarize(rows),
                  paired_auto_minus_baseline=comparisons,
                  by_world={w: summarize([r for r in rows if r['world'] == w])
                            for w in sorted(set(r['world'] for r in rows))},
                  by_condition={c: summarize([r for r in rows if r['condition'] == c])
                                for c in sorted(set(r['condition'] for r in rows))})
    (output/'summary.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('matrix', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.matrix, args.output)['by_method'], indent=2))
