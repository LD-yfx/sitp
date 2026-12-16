"""Spatial predictions, survey provenance and the two-route decision boundary."""
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
import math

import numpy as np
import pytest

from quality_aware_navigation.forecast import (
    CONSTANT, DIRECT, LIVE, MAP, NEIGHBOUR, Prediction, branch_indices, combine,
    comparison, passage_masks, predict)
from quality_aware_navigation.grid import GridSpec, QualityGrid
from quality_aware_navigation.model import CostModel
from quality_aware_navigation.survey import aggregate, load_survey, project, survey_cells


def scene():
    spec = GridSpec(10, 9, .2)
    risk = np.full(spec.shape, .3)
    risk[5:] = .6
    risk[4] = np.nan
    probes = branch_indices(spec, [[[.5, .5], [1.5, .5]], [[.5, 1.3], [1.5, 1.3]]])
    return QualityGrid.empty(spec, 'windowed'), Prediction(spec, risk, np.isfinite(risk), 'abc'), probes


def test_weak_along_parallel_walls_and_beyond_range():
    spec = GridSpec(33, 33, .1)
    corridor = np.zeros(spec.shape, int)
    corridor[[8, 24]] = 100
    room = corridor.copy()
    room[:, [8, 24]] = 100
    values = [predict(spec, spec, data, r).risk[16, 16]
              for data, r in [(corridor, 1.5), (room, 1.5), (room, .5)]]
    assert values[0] == pytest.approx(1.)
    assert values[1] < .3
    assert values[2] == 1.


def test_unknown_occludes_rays_and_never_counts_as_a_landmark():
    spec = GridSpec(11, 11, .1)
    raster = np.full(spec.shape, 100)
    raster[1:-1, 1:-1] = -1
    raster[5, 5] = 0
    prior = predict(spec, spec, raster)
    assert prior.risk[5, 5] == 1.
    assert np.isfinite(prior.risk).sum() == 1
    assert not prior.safe.any()


def test_rotated_map_and_bounds():
    spec = GridSpec(4, 4, 1., origin_x=4., yaw=math.pi/2)
    quality = GridSpec(5, 4, 1.)
    data = np.zeros(spec.shape, int)
    data[0, 0] = 100
    prior = predict(quality, spec, data)
    assert np.isnan(prior.risk[0, 3]) and np.isnan(prior.risk[:, 4]).all()
    assert np.isfinite(prior.risk[0, 0])
    with pytest.raises(ValueError):
        predict(quality, replace(spec, frame='odom'), data)
    with pytest.raises(ValueError):
        predict(quality, spec, data-1000)


def test_single_hop_projection_blocks_walls_and_row_wrap():
    safe = np.ones((3, 5), bool)
    safe[:, 2] = False
    values, direct = project([[4, .9], [2, .2]], safe)
    assert direct.sum() == 1
    assert np.isfinite(values).sum() == 3
    assert np.isnan(values[1, 0]) and np.isnan(values[:, :3]).all()


def test_one_vote_per_trip_and_direction():
    grid, pred, _ = scene()
    row = dict(timestamp=3., coordinate_frame='map', x=.1, y=.1, q_fused=.8,
               laser_status='ok', visual_status='ok')
    cells = survey_cells(grid.spec, [row]*40+[dict(row, timestamp=8., q_fused=0.)], 1., 4.)
    assert cells == [[0, .8]]
    data = dict(occupancy_digest='abc', occupancy=asdict(grid.spec), quality=asdict(grid.spec),
                runs=[{'outbound': cells, 'return': [[0, .3]]}])
    assert np.isnan(aggregate(data, pred, grid.spec, 'outbound', CostModel())[0]).all()
    data['runs'].append({'outbound': cells, 'return': [[0, .2]]})
    risk, source = aggregate(data, pred, grid.spec, 'outbound', CostModel(mode='linear'))
    assert risk[0, 0] == pytest.approx(.2)
    assert (source[0, 0], source[0, 1], source[0, 2]) == (DIRECT, NEIGHBOUR, 0)
    assert aggregate(data, pred, grid.spec, 'return', CostModel())[0][0, 0] > .75
    with pytest.raises(ValueError, match='mismatch'):
        aggregate(data, replace(pred, fingerprint='other'), grid.spec, 'return', CostModel())


@pytest.mark.parametrize('issue', ['expired', 'duplicate', 'model', 'leaked'])
def test_reject_invalid_survey(tmp_path, issue):
    expires = datetime.now(timezone.utc)+timedelta(days=-1 if issue == 'expired' else 1)
    data = dict(schema='directional_survey_v1', model_id='valid', expires=expires.isoformat(),
                runs=[dict(run_id='a', csv_sha256='1'),
                      dict(run_id='b', csv_sha256='1' if issue == 'duplicate' else '2')])
    path = tmp_path/'survey.json'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_survey(path, 'bad' if issue == 'model' else 'valid', 'a' if issue == 'leaked' else 'c')


def test_both_branches_and_flip():
    grid, pred, probes = scene()
    assert comparison(pred.risk, probes)['common'] == 1.
    masks = passage_masks(pred.safe, probes)
    assert not np.any(masks[0] & masks[1])
    assert masks[1][5, 4] and not masks[1][5, 0]
    for risk in [pred.risk, pred.risk[::-1]]:
        costs, sources, info = combine(CostModel(), grid, 5., 'map', replace(pred, risk=risk), probes=probes)
        assert info['decision'] == 'active'
        assert np.array_equal(sources == MAP, np.isfinite(risk))
        assert costs[4, 4] == 140
        assert (costs[2, 4] < costs[6, 4]) == (risk[2, 4] < risk[6, 4])
        assert costs[:, 4].max() == 200
        assert not grid.known.any()


def test_constant_control_and_abstention():
    grid, pred, probes = scene()
    costs, source, _ = combine(CostModel(), grid, 8., 'constant', pred, probes=probes)
    assert (costs == 140).all() and (source == CONSTANT).all()
    pred.risk[5:] = .3
    costs, _, info = combine(CostModel(), grid, 8., 'map', pred, probes=probes)
    assert info['decision'] == 'indistinguishable' and not costs.any()
    pred.risk[5:] = np.nan
    costs, _, info = combine(CostModel(), grid, 8., 'map', pred, probes=probes)
    assert info['decision'] == 'insufficient_common_support' and not costs.any()
    assert passage_masks(np.ones_like(pred.safe), probes) is None


def test_sync_age_covariance_and_one_sided_history():
    grid, pred, probes = scene()
    pred.risk[0] = .65
    prior = np.full(grid.spec.shape, np.nan)
    prior[:4] = .1
    history = prior, np.full(grid.spec.shape, DIRECT, np.uint8)
    args = (CostModel(), grid, 8., 'fused', pred, history, probes)
    base, sources, info = combine(*args)
    assert info['history_common'] == 0 and not (sources & DIRECT).any()
    assert combine(*args, sigma=.2)[0][0, 0] > base[0, 0]
    grid.known[0, :4] = True
    grid.last_observed[0, :4] = [7.9, 7.9, 7.9, 6.]
    grid.count[0, :4] = [1, 1, 40, 40]
    grid.mean[0, :4] = [0., 1., 1., 0.]
    costs, source, _ = combine(*args)
    assert list(source[0, :4]) == [LIVE, MAP, LIVE, MAP]
    assert costs[0, 0] > costs[0, 1] > costs[0, 2]
    assert costs[0, 3] == base[0, 3]
    grid.last_observed[0, 2] = 9.
    with pytest.raises(ValueError, match='future'):
        combine(*args)
