"""Numeric unit fixtures only; none of these rows are simulation experiments."""
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from quality_localization_benchmark import calibration as c
from quality_localization_benchmark.dynamic_evidence import sensor_effect, route_evidence
from quality_localization_benchmark.evaluation import summarize_quality_relation


def test_no_model_is_written_without_complete_independent_development_runs(tmp_path):
    output = tmp_path/'model'
    with pytest.raises(ValueError, match='0/24'):
        c.main(['--data-root', str(tmp_path), '--output', str(output)])
    assert not output.exists()


def test_test_set_cannot_be_used_for_calibration(tmp_path):
    (tmp_path/'module_one.csv').write_text('timestamp\n')
    (tmp_path/'manifest.json').write_text(json.dumps(dict(phase='test', map_id='test_ring', seed=100, condition='visual')))
    (tmp_path/'result.json').write_text('{}')
    with pytest.raises(ValueError, match='development identities'):
        c.development_rows(tmp_path)


def test_numerical_training_export_and_tamper_guard(tmp_path):
    rows = []
    rng = np.random.default_rng(12)
    for run in range(3):
        for x in rng.uniform(0, 1, (60, 5)):
            rows.append(dict(zip(c.FEATURES, x), run_id=str(run), split='train' if run < 2 else 'validation',
                             target=1/(1+np.exp(-2*x[0]))))
    model, status = c.fit(rows)
    predicted = c.predict(model, [[r[f] for f in c.FEATURES] for r in rows])
    assert np.mean((predicted-np.array([r['target'] for r in rows]))**2) < .002
    path = tmp_path/'unit_only.yaml'; c.save_model(path, model)
    storage = cv2.FileStorage(str(path), cv2.FILE_STORAGE_READ)
    assert storage.getNode('weight1').mat().shape == (8, 5)
    assert storage.getNode('model_type').string() == c.MODEL_TYPE
    storage.release()
    path.with_suffix('.report.json').write_text(json.dumps(dict(status='unit_fixture', run_count=24,
        model_type=c.MODEL_TYPE, model_sha256=c.digest(path), test_data_used=False)))
    with pytest.raises(ValueError, match='complete-development'):
        c.validate_model(path)


def test_sensor_effect_needs_source_pairs_and_recovery_not_event_notifications():
    assert not sensor_effect([], {'epoch': 1}, 40)['verified']
    pairs = [dict(kind=k, t=t, raw_sha256='raw', output_sha256='fault' if 9 <= t < 29 else 'raw')
             for k in ('scan', 'image') for t in (2, 3, 4, 12, 13, 14, 31, 32, 33)]
    assert sensor_effect(pairs, {'epoch': 1}, 40)['verified']
    pairs[-1]['output_sha256'] = 'fault'
    assert not sensor_effect(pairs, {'epoch': 1}, 40)['verified']


def test_repeated_path_is_not_a_route_switch():
    def plan(t, y):
        return dict(t=t, points=[[-1., y], [1., y]])
    state = dict(scheduled_activation_ros=8, scheduled_release_ros=28)
    assert not route_evidence([plan(1, -3), plan(12, -3)], state)['observed_detour']
    assert route_evidence([plan(1, -3), plan(12, 3)], state)['observed_detour']


def test_quality_macro_gives_long_and_short_runs_equal_units():
    rows = [dict(run_id='long', q_fused=i/100, error_position_m=i/100) for i in range(100)]
    rows += [dict(run_id='short', q_fused=i/3, error_position_m=1-i/3) for i in range(4)]
    report = summarize_quality_relation(rows)
    macro = report['run_macro']['q_fused']['current']
    assert macro['n_runs'] == 2
    assert macro['rho_median'] == pytest.approx(0.)
    assert macro['negative_direction_runs'] == macro['positive_direction_runs'] == 1
