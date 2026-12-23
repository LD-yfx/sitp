import numpy as np
from quality_aware_navigation.topology import extract
from quality_aware_navigation.planning import path_is_valid


def test_vertical_three_passages():
    mask = np.ones((46, 60), bool)
    mask[12:34, 12:24] = mask[12:34, 36:48] = False
    start, goal = (30, 3), (30, 42)
    graph = extract(mask, start, goal)
    assert len(graph.routes) == 3 and graph.forks
    assert all(path_is_valid(p, ~mask) for p in graph.routes)
    assert len(extract(mask, goal, start, k=2).routes) == 2
    mask[22, :] = False
    assert not extract(mask, start, goal).routes
    assert not extract(mask, (-1, 0), goal).routes
    assert len(extract(np.ones_like(mask), goal, start).routes) == 1


def test_propagate_weak_stretch_and_recovery():
    from quality_aware_navigation.uncertainty import rollout
    p = [(i, 1) for i in range(31)]
    weak = rollout(p, [1.]*16+[0.]*15, .2, .08)
    even = rollout(p, [1., 0.]*15+[1.], .2, .08)
    assert weak['weak_m'] > 2.9 and weak['peak_m'] > even['peak_m']
    assert weak['recovery_m'] and weak['end_m'] < weak['peak_m']
    assert weak['score'] > even['score']


def test_segments_and_conflict():
    from quality_aware_navigation.survey import segments, votes
    from quality_aware_navigation.forecast import Prediction, DIRECT
    from quality_aware_navigation.grid import QualityGrid, GridSpec
    from quality_aware_navigation.adaptive import fuse, Sensors
    from dataclasses import asdict
    spec = GridSpec(10, 5, .2)
    grid = QualityGrid.empty(spec)
    safe = np.ones(spec.shape, bool)
    safe[1] = False
    prediction = Prediction(spec, np.full(spec.shape, .4), safe, 'abc')
    survey = dict(occupancy_digest='abc', occupancy=asdict(spec), quality=asdict(spec),
                  runs=[{'outbound': [[0, q]]} for q in (.9, .91, .92)])
    layers, direct = votes(survey, prediction, spec, 'outbound')
    assert np.isnan(layers[:, 2]).all() and np.isnan(layers[:, :, 4:]).all()
    p = [(i, 0) for i in range(10)]
    h = segments(p, .2, layers, direct)
    assert h['reliability'][0] > 0 and h['reliability'][4] == 0
    quarantine = set()
    def run():
        return fuse(prediction, p, h, quarantine, grid, 1., Sensors(), np.arange(10), [])
    before, sources = run()
    assert sources[0] & DIRECT and before[0] < .4
    grid.known[0, 0], grid.count[0, 0], grid.mean[0, 0] = True, 6, .05
    assert not run()[1][0] & DIRECT and quarantine == {0}
    layers[0, 0] = .05
    assert segments(p, .2, layers, direct)['reliability'][0] == 0


def test_replan_hysteresis_and_obstacle_priority():
    from quality_aware_navigation.guidance import Selector, obstacle_mask
    from quality_aware_navigation.grid import GridSpec
    select = Selector()
    assert select.choose([1., 2.], 0.)[0] == 0
    assert select.choose([1., .8], 1.)[0] == 0
    assert select.choose([1., .8], 2.)[0] == 0
    assert select.choose([1., .8], 2.25)[0] == 0
    assert select.choose([1., .8], 2.5) == (1, 'risk_change')
    assert select.choose([1., np.inf], 2.6) == (0, 'obstacle')
    assert select.choose([np.inf, np.inf], 2.7) == (None, 'blocked')
    spec = GridSpec(4, 1, 1.)
    assert obstacle_mask(spec, spec, [252, 253, 254, 255]).tolist() == [[False, True, True, True]]


def test_history_append_checks_identity_expiry_and_duplicate_content():
    import pytest
    from quality_aware_navigation.survey import merge_survey
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)

    def snapshot(run, days):
        return dict(schema='directional_survey_v1', model_id='test', map_id='fixture',
                    occupancy={}, quality={}, occupancy_digest='1234',
                    runs=[dict(run_id=run, csv_sha256=run)],
                    expires=(now+timedelta(days=days)).isoformat())

    old, new = snapshot('a', 1), snapshot('b', 2)
    combined = merge_survey(old, new)
    assert len(combined['runs']) == 2 and len(old['runs']) == 1
    assert combined['expires'] == old['expires']
    for bad in (old, snapshot('b', -1), dict(new, model_id='changed'),
                dict(new, runs=[dict(run_id='b', csv_sha256='a')])):
        with pytest.raises(ValueError):
            merge_survey(old, bad)


def test_guidance_penalizes_risky_corridor_and_clears_blocked_routes():
    from quality_aware_navigation.grid import GridSpec, QualityGrid
    from quality_aware_navigation.forecast import Prediction
    from quality_aware_navigation.guidance import Guidance
    from quality_aware_navigation.adaptive import Sensors
    spec = GridSpec(61, 45, .2, -5., 21., yaw=.37)
    mask = np.ones(spec.shape, bool)
    mask[13:32, 20:41] = False
    grid = QualityGrid.empty(spec)
    endpoints = [spec.cell_center(x, 22) for x in (4, 56)]
    risk = np.full(mask.shape, .15)
    risk[:13] = .95
    prediction = Prediction(spec, risk, mask, 'unit')
    guidance = Guidance(prediction, endpoints, 'auto_map')
    assert len(guidance.parts) == 2
    costs, _, info = guidance.update(grid, 0., Sensors(), (4, 22))
    assert info['selected'] is not None
    assert costs[:13, 30].max() > 0 and not costs[32:, 30].any()
    assert costs.max() <= 130 and not costs[~mask].any()
    assert not costs[22, 4] and not costs[22, 56]
    costs, _, info = guidance.update(grid, .1, Sensors(), (4, 22), mask)
    assert not costs.any() and info['decision'] == 'blocked'


def test_forecast_monotonicity_and_sensor_dropout():
    from pathlib import Path
    import json
    from quality_aware_navigation import adaptive
    model = json.loads(Path(adaptive.__file__).with_name('horizons.json').read_text())
    s = adaptive.Sensors(sigma=.1, yaw_sigma=.05, laser=.8, visual=.6)
    predictions = s.estimate(model)
    assert len(predictions) == 3 and predictions == sorted(predictions)
    assert predictions[0] > 0
    s.age = .51
    assert not s.estimate(model)
    s.age = .1
    s.visual = None
    assert not s.estimate(model)


def test_grouped_statistics_keep_conditions_together():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1]/'scripts/analyze_guidance.py'
    spec = importlib.util.spec_from_file_location('analysis', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pairs = [(dict(world=w, seed=s, error=3.), dict(error=4.))
             for w in ('A', 'B') for s in range(3) for _ in range(4)]
    result = module.compare(pairs, 'error')
    assert result['pairs'] == 24 and result['blocks'] == 6
    assert result['ci95'] == [-1., -1.] and result['sign_flip_p'] == .03125
    assert module.compare([], 'error') is None


def test_first_preference_requires_a_margin_and_both_histories():
    from quality_aware_navigation.guidance import first_preference
    good = dict(score=80, length_m=10., exclusive_support=.6, blocked=False)
    second = dict(score=100, length_m=11., exclusive_support=.9, blocked=False)
    assert first_preference([good, second]) is None
    assert first_preference([dict(good, score=95), second]) == 'close_scores'
    assert first_preference([dict(good, length_m=13), second]) == 'detour_limit'
    assert first_preference([good, dict(second, exclusive_support=.49)]) == 'weak_history'
    assert first_preference([good, second], True) == 'incomplete_network'
    assert first_preference([good, dict(second, blocked=True, exclusive_support=0)]) is None


def test_guard_abstains_until_obstacle_and_nohead_disables_prediction():
    import json
    from pathlib import Path
    from quality_aware_navigation import adaptive
    from quality_aware_navigation.forecast import Prediction
    from quality_aware_navigation.grid import GridSpec, QualityGrid
    from quality_aware_navigation.guidance import Guidance
    spec = GridSpec(61, 45, .2)
    safe = np.ones(spec.shape, bool)
    safe[13:32, 20:41] = False
    grid = QualityGrid.empty(spec)
    risk = np.full(spec.shape, .15)
    risk[:13] = .95
    pred = Prediction(spec, risk, safe, 'unit')
    ends = [spec.cell_center(x, 22) for x in (4, 56)]
    model = json.loads(Path(adaptive.__file__).with_name('horizons.json').read_text())
    obs = adaptive.Sensors(laser=.7, visual=.8, sigma=.08, yaw_sigma=.02)
    guarded = Guidance(pred, ends, 'auto_guarded', model=model)
    for t in (0, 1):
        cost, _, info = guarded.update(grid, t, obs, (4, 22))
        assert info['decision'] == 'weak_history' and info['selected'] is None
        assert not cost.any() and json.loads(info['future_max_m'])
    obstacle = np.zeros_like(safe)
    obstacle[:13, 30] = True
    cost, _, info = guarded.update(grid, 2, obs, (4, 22), obstacle)
    assert info['selected'] is not None and cost.any()
    off = Guidance(pred, ends, 'auto_nohead', model=model)
    assert off.update(grid, 1, obs, (4, 22))[2]['future_max_m'] == '[]'
    obs.visual_age = .51
    assert not obs.estimate(model)


def test_stable_history_is_distinct_from_shared_trunk():
    from quality_aware_navigation.forecast import Prediction
    from quality_aware_navigation.grid import GridSpec, QualityGrid
    from quality_aware_navigation.guidance import Guidance
    from quality_aware_navigation.adaptive import Sensors
    spec = GridSpec(61, 45, .2)
    safe = np.ones(spec.shape, bool)
    safe[13:32, 20:41] = False
    pred = Prediction(spec, np.full(spec.shape, .35), safe, 'unit')
    ends = [spec.cell_center(x, 22) for x in (4, 56)]
    votes = np.full((3, *safe.shape), np.nan)
    votes[:, :, :9] = .9
    def run():
        guidance = Guidance(pred, ends, 'auto_guarded', history=(votes, np.isfinite(votes).sum(0)))
        return guidance.update(QualityGrid.empty(spec), 1., Sensors(), (4, 22))
    assert run()[2]['decision'] == 'weak_history'
    votes[:, :, :] = .95
    votes[:, :13, :] = .1
    cost, _, info = run()
    assert info['selected'] is not None and cost.max() > 0
