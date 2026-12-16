"""Fit 1/2/3 second maximum position-error predictors on independent fixed runs."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import numpy as np

from quality_aware_navigation.uncertainty import features, horizons


def samples(directory):
    def rows(name):
        with (directory/(name+'.jsonl')).open() as f:
            return [json.loads(line) for line in f]
    error = rows('error_rows')
    times = np.array([r['t'] for r in error])
    values = np.array([r['error_position_m'] for r in error])
    with (directory/'module_one.csv').open() as f:
        metrics = [r for r in csv.DictReader(f) if r['laser_status'] == 'ok'
                   and r['visual_status'] == 'ok']
    stamps = np.array([float(r['timestamp']) for r in metrics])
    last = -math.inf
    for r in rows('estimates'):
        t = r['t']
        if t-last < .24 or t < times[0] or t+3 > times[-1]:
            continue
        j = stamps.searchsorted(t, side='right')-1
        if j < 0 or t-stamps[j] > .5:
            continue
        a, b, c, d = times.searchsorted(t+np.arange(4), side='right')
        if min(b-a, c-b, d-c) < 20 or np.diff(times[a-1:d]).max(initial=0) > .2:
            continue
        x = features(math.sqrt(r['covariance_x']+r['covariance_y']), math.sqrt(r['covariance_yaw']),
                     r['vx'], r['wz'], float(metrics[j]['q_laser']), float(metrics[j]['q_visual']))
        yield x, [values[a:i].max() for i in (b, c, d)]
        last = t


def fit(x, y):
    mu, sd = x.mean(0), np.maximum(x.std(0), .001)
    z = np.column_stack([np.ones(len(x)), (x-mu)/sd])
    ridge = np.diag([0]+[.05*len(x)]*6)
    w = np.linalg.solve(z.T@z+ridge, z.T@y)
    return dict(mean=mu.tolist(), scale=sd.tolist(), weights=w.tolist())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--holdout', type=int, default=93)
    p.add_argument('runs', type=Path, nargs='+')
    args = p.parse_args()
    train, valid, ids = [], [], {}
    for path in args.runs:
        m, r = [json.loads((path/f'{name}.json').read_text()) for name in ('manifest', 'result')]
        if (not r['valid_evidence'] or m['metadata']['split'] != 'development'
                or m['method'] != 'geometric' or not m['arguments'].get('survey_via')
                or m['run_id'] != r['run_id'] or m['run_id'] in ids):
            raise ValueError(f'invalid development run {path}')
        ids[m['run_id']] = hashlib.sha256((path/'manifest.json').read_bytes()).hexdigest()
        (valid if m['seed'] == args.holdout else train).extend(samples(path))
    x, y = map(np.asarray, zip(*train))
    xv, yv = map(np.asarray, zip(*valid))
    model = fit(x, y)
    pred = np.array([horizons(model, row) for row in xv])
    model.update(holdout=args.holdout, manifests=ids, train_samples=len(y), validation_samples=len(yv),
                 mae_m=np.abs(pred-yv).mean(0).tolist(),
                 constant_mae_m=np.abs(y.mean(0)-yv).mean(0).tolist())
    args.output.write_text(json.dumps(model, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
