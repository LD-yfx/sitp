"""Offline AMCL navigation-quality MLP. Truth never enters the online network.

Requires all 24 independent development runs. Seeds 0/1 train; seed 2 validates.
No historical proxy model or held-out test run is accepted by this entrypoint.
The output is an empirical score, not a localization estimate or probability.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

FEATURES = ('q_laser', 'q_visual', 'illumination_quality', 'geometry_complexity', 'openness')
MODEL_TYPE = 'amcl_quality_mlp_v1'


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def expected_identities():
    return {(m, s, c) for m in ('dev_asymmetric', 'dev_rooms')
            for s in (0, 1, 2) for c in ('normal', 'visual', 'laser', 'combined')}


def development_rows(root):
    rows, sources, identities = [], {}, set()
    for path in sorted(Path(root).rglob('module_one.csv')):
        directory = path.parent
        manifest = json.loads((directory/'manifest.json').read_text())
        result = json.loads((directory/'result.json').read_text())
        identity = (manifest['map_id'], manifest['seed'], manifest['condition'])
        if manifest.get('phase') != 'calibration' or identity not in expected_identities():
            raise ValueError('calibration accepts only frozen development identities: '+str(directory))
        if identity in identities:
            raise ValueError('duplicate development identity; select one preregistered attempt explicitly')
        if (manifest.get('method') != 'geometric' or
                manifest.get('estimator') != 'AMCL laser localization' or
                result.get('valid_evidence') is not True or result.get('pose_metrics_valid') is not True):
            raise ValueError('independent geometric development evidence required: '+str(directory))
        identities.add(identity)
        required = [path, directory/'manifest.json', directory/'result.json',
                    directory/'quality_pairs.jsonl', directory/'graph_ready.json', directory/'bag/metadata.yaml']
        bags = sorted((directory/'bag').glob('*.db3*'))
        if not bags:
            raise ValueError('raw development sensor bag missing: '+str(directory))
        for source in required+bags:
            sources[str(source.resolve())] = digest(source)
        with path.open(newline='') as stream:
            features = {float(r['timestamp']): r for r in csv.DictReader(stream)}
        count = 0
        for line in (directory/'quality_pairs.jsonl').read_text().splitlines():
            pair = json.loads(line)
            if pair.get('pair_status') != 'matched':
                continue
            feature = features.get(pair['t'])
            if feature is None:
                raise ValueError('quality pair timestamp absent from actual module-one output')
            if feature['strategy'] not in ('rule_fallback', 'both_degraded', 'domain_guard_rule_fallback'):
                raise ValueError('development collection must use uncalibrated rule scores')
            x = [float(feature[f]) for f in FEATURES]
            e, yaw = float(pair['error_position_m']), float(pair['error_yaw_rad'])
            if not all(math.isfinite(v) for v in x+[e, yaw]) or min(e, yaw) < 0:
                raise ValueError('nonfinite or negative development observation')
            rows.append(dict(run_id=manifest['run_id'], map_id=identity[0], seed=identity[1],
                             condition=identity[2], split='validation' if identity[1] == 2 else 'train',
                             t=pair['t'], **dict(zip(FEATURES, x)),
                             target=math.exp(-math.hypot(e/.3, yaw/math.radians(10))),
                             rule_quality=float(feature['q_fused'])))
            count += 1
        if count < 20:
            raise ValueError('fewer than 20 paired samples in development run: '+str(identity))
    if identities != expected_identities():
        raise ValueError(f'complete development matrix required: found {len(identities)}/24 runs')
    return rows, sources


def unpack(theta):
    return theta[:40].reshape(8, 5), theta[40:48], theta[48:56], theta[56]


def predict(model, x):
    w1, b1, w2, b2 = (model[k] for k in ('weight1', 'bias1', 'weight2', 'bias2'))
    h = np.maximum(0., ((np.asarray(x)-model['mean'])/model['scale']) @ w1.T+b1.ravel())
    z = h @ w2.ravel()+b2.item()
    return 1/(1+np.exp(-np.clip(z, -40, 40)))


def fit(rows):
    from scipy.optimize import minimize
    train = [r for r in rows if r['split'] == 'train']
    x = np.array([[r[k] for k in FEATURES] for r in train])
    y = np.array([r['target'] for r in train])
    mean, scale = x.mean(axis=0), np.maximum(x.std(axis=0), 1.e-6)
    x = (x-mean)/scale
    counts = Counter(r['run_id'] for r in train)
    weights = np.array([1/counts[r['run_id']] for r in train]); weights /= weights.sum()
    rng = np.random.default_rng(20261031)
    initial = rng.normal(0, .1, 57)

    def objective(theta):
        w1, b1, w2, b2 = unpack(theta)
        z1 = x@w1.T+b1; h = np.maximum(0., z1)
        p = 1/(1+np.exp(-np.clip(h@w2+b2, -40, 40)))
        error = p-y
        dz = 2*weights*error*p*(1-p)
        dh = dz[:, None]*w2*(z1 > 0)
        gradient = np.concatenate([(dh.T@x).ravel(), dh.sum(axis=0), h.T@dz, [dz.sum()]])
        return np.sum(weights*error**2)+1.e-4*np.sum(theta**2), gradient+2.e-4*theta

    solved = minimize(objective, initial, method='L-BFGS-B', jac=True,
                      options={'maxiter': 250, 'ftol': 1.e-10})
    w1, b1, w2, b2 = unpack(solved.x)
    return dict(mean=mean[None, :], scale=scale[None, :], weight1=w1,
                bias1=b1[:, None], weight2=w2[None, :], bias2=np.array([[b2]])), dict(
                    optimizer='L-BFGS-B', success=bool(solved.success), message=str(solved.message),
                    iterations=int(solved.nit), loss=float(solved.fun), random_seed=20261031)


def save_model(path, model):
    import cv2
    file = cv2.FileStorage(str(path), cv2.FILE_STORAGE_WRITE)
    for key, value in dict(model_type=MODEL_TYPE, target='independent_amcl_pose_error',
                           features=','.join(FEATURES), **model).items():
        file.write(key, value)
    file.release()


def validate_model(path):
    path = Path(path).resolve()
    report = json.loads(path.with_suffix('.report.json').read_text())
    if (report.get('status') != 'trained_on_complete_development_matrix' or
            report.get('model_sha256') != digest(path) or report.get('run_count') != 24 or
            report.get('test_data_used') is not False or report.get('model_type') != MODEL_TYPE):
        raise ValueError('model requires a matching complete-development calibration report')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    rows, sources = development_rows(args.data_root)  # Fail before writing a model.
    output = Path(args.output).resolve(); output.mkdir(parents=True, exist_ok=False)
    model, optimizer = fit(rows)
    save_model(output/'amcl_quality.yaml', model)
    scores = predict(model, [[r[k] for k in FEATURES] for r in rows])
    run_reports = []
    for run in sorted({r['run_id'] for r in rows}):
        indices = [i for i, r in enumerate(rows) if r['run_id'] == run]
        selected = [rows[i] for i in indices]
        y = np.array([r['target'] for r in selected])
        run_reports.append(dict(run_id=run, split=selected[0]['split'], n=len(indices),
            mlp_mse=float(np.mean((scores[indices]-y)**2)),
            rule_mse=float(np.mean((np.array([r['rule_quality'] for r in selected])-y)**2))))
    with (output/'training_rows.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    report = dict(status='trained_on_complete_development_matrix', model_type=MODEL_TYPE,
                  target='exp(-hypot(position_error/0.30m,yaw_error/10deg)); empirical score',
                  features=FEATURES, test_data_used=False, run_count=24, sources_sha256=sources,
                  split={'train_seeds': [0, 1], 'validation_seeds': [2]}, optimizer=optimizer,
                  model_sha256=digest(output/'amcl_quality.yaml'), runs=run_reports,
                  scope='AMCL navigation quality scoring; no multimodal pose fusion',
                  online_weights='w_laser=1,w_visual=0 describe localizer inputs, not network attribution')
    (output/'amcl_quality.report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(output=str(output), runs=len(run_reports), model_sha256=report['model_sha256'])))


if __name__ == '__main__':
    main()
