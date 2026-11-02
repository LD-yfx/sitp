#!/usr/bin/python3
"""Development-only calibration analysis and optional C++ inference parity audit."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean, median

import cv2
import numpy as np
from scipy.stats import spearmanr
from quality_localization_benchmark.calibration import FEATURES, predict, validate_model


def model_data(path):
    storage = cv2.FileStorage(str(path), cv2.FILE_STORAGE_READ)
    model = {k: storage.getNode(k).mat() for k in ('mean', 'scale', 'weight1', 'bias1', 'weight2', 'bias2')}
    storage.release(); return model


def rho(q, e):
    return float(spearmanr(q, e).correlation) if len(q) > 1 and np.ptp(q) > 0 and np.ptp(e) > 0 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', required=True); parser.add_argument('--development', required=True)
    parser.add_argument('--output', required=True); parser.add_argument('--runtime-trial')
    args = parser.parse_args(); path = Path(args.model)
    report = validate_model(path); model = model_data(path)
    output = Path(args.output); output.mkdir(parents=True, exist_ok=False)
    with (path.parent/'training_rows.csv').open(newline='') as stream:rows = list(csv.DictReader(stream))
    predicted = predict(model, [[float(r[k]) for k in FEATURES] for r in rows])
    by_run = defaultdict(list)
    for row, score in zip(rows, predicted):by_run[row['run_id']].append((row, float(score)))
    metrics = []
    for run_id, selected in by_run.items():
        evidence = Path(args.development)/'runs'/run_id/'artifacts'
        pairs = {r['t']: r for r in map(json.loads, (evidence/'quality_pairs.jsonl').read_text().splitlines())}
        group = dict(run_id=run_id, split=selected[0][0]['split'], map_id=selected[0][0]['map_id'], condition=selected[0][0]['condition'])
        for horizon, target in (('current', 'error_position_m'), ('future_1s', 'future_1s_max_error_m')):
            chosen = [(row, score, pairs[float(row['t'])][target]) for row, score in selected if pairs[float(row['t'])].get(target) is not None]
            errors = [p[2] for p in chosen]
            metrics.append(dict(group, horizon=horizon, n=len(chosen),
                calibrated_rho=rho([p[1] for p in chosen], errors),
                rule_rho=rho([float(p[0]['rule_quality']) for p in chosen], errors)))
    aggregate = []
    for split in ('train', 'validation'):
        for horizon in ('current', 'future_1s'):
            selected = [r for r in metrics if r['split'] == split and r['horizon'] == horizon]
            for field in ('rule_rho', 'calibrated_rho'):
                values = [r[field] for r in selected if r[field] is not None]
                aggregate.append(dict(split=split, horizon=horizon, field=field, n_runs=len(values),
                    median_run_rho=median(values) if values else None, negative_runs=sum(v < 0 for v in values)))
    with (output/'per_run_correlations.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(metrics[0])); writer.writeheader(); writer.writerows(metrics)
    parity = None
    if args.runtime_trial:
        with (Path(args.runtime_trial)/'module_one.csv').open(newline='') as stream:
            runtime = [r for r in csv.DictReader(stream) if r['strategy'] == 'amcl_mlp']
        values = predict(model, [[float(r[k]) for k in FEATURES] for r in runtime])
        delta = np.abs(values-np.array([float(r['q_fused']) for r in runtime]))
        parity = dict(rows=len(runtime), maximum_absolute_difference=float(delta.max()) if len(delta) else None,
                      passed=bool(len(delta) and delta.max() < 1.e-6))
    result = dict(model_sha256=report['model_sha256'], test_data_used=False, unit='complete_run',
                  split=report['split'], optimizer=report['optimizer'], aggregate=aggregate, runtime_parity=parity)
    (output/'analysis.json').write_text(json.dumps(result, indent=2)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout='constrained')
    for ax, split in zip(axes, ('train', 'validation')):
        selected = [r for r in report['runs'] if r['split'] == split]
        x = np.arange(len(selected)); ax.bar(x-.18, [r['rule_mse'] for r in selected], .36, label='rule')
        ax.bar(x+.18, [r['mlp_mse'] for r in selected], .36, label='calibrated MLP')
        ax.set(title=split, xlabel='Complete development run', ylabel='Quality-target MSE (not pose RMSE)'); ax.legend()
    fig.suptitle('Offline independent-AMCL quality calibration; no test data or navigation-benefit claim')
    fig.savefig(output/'quality_target_mse.png', dpi=160); plt.close(fig)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':main()
