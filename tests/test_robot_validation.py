import csv
from collections import Counter
from pathlib import Path
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from prepare_robot_validation import prepare
from score_robot_validation import measure


def test_offline_robot_preparation(tmp_path):
    out = tmp_path/'trials'
    path = ROOT/'ros2_ws/src/quality_localization_benchmark/guidance_worlds/fork_equal/map.yaml'
    prepare(path, [-4.8, 0.], [4.8, 0.], .32, 10., out)
    rows = list(csv.DictReader((out/'trials.csv').open()))
    assert len(rows) == len(set(r['run_id'] for r in rows)) == 36
    assert len(Counter((r['method'], r['order']) for r in rows)) == 9
    assert set(Counter((r['method'], r['order']) for r in rows).values()) == {4}
    p = yaml.safe_load((out/'evaluator.yaml').read_text())['/**']['ros__parameters']
    assert p['frames']['target'] == 'map' and p['fusion']['strategy'] == 'rule'
    assert p['map']['width'] == 60 and p['map']['height'] == 40
    with pytest.raises(ValueError, match='fork'):
        prepare(path, [0., 0.], [4.8, 0.], .32, 10., tmp_path/'bad')


def test_reference_alignment_and_gaps():
    ref = [(10.+i/20, i/20, 0.) for i in range(101)]
    est = [(10.+i/10, i/10+.03, .04) for i in range(51)]
    metrics = measure(est, ref, 10., 15.)
    assert metrics['coverage'] == 1.
    assert metrics['rmse_m'] == pytest.approx(.05)
    assert metrics['p95_m'] == pytest.approx(.05)
    assert measure(est, ref[:40]+ref[60:], 10., 15.)['rmse_m'] is None
    with pytest.raises(ValueError):
        measure(est, [], 10., 15.)
