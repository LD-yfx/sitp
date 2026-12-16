import pytest

from quality_localization_benchmark.forecast_evidence import route_results, crossing


def test_planned_and_executed_crossings_are_distinct():
    plans = [dict(frame='map', t=t, points=[[-1, y], [1, y]]) for t, y in
             [(1., 1.), (3., -1.), (3.5, 1.)]]
    truth = [dict(t=t, x=t-4., y=2.) for t in (3., 4., 5.)]
    rows = route_results([dict(mission_start=2., mission_end=6.)], plans, truth,
                         [dict(t=4., error_position_m=.1)], 'dev_asymmetric')
    assert rows[0]['first_plan']['branch'] == 'south'
    assert rows[0]['actual'] == dict(t=4., branch='north', y=2.)
    assert rows[0]['branch_rmse_m'] == pytest.approx(.1)
    assert crossing([(-1., 0.), (-.2, 2.)]) is None


def test_did_not_cross_retains_null_error():
    rows = route_results([dict(mission_start=2., mission_end=6.)], [], [], [], 'dev_asymmetric')
    assert rows == [dict(first_plan=None, actual=None, branch_rmse_m=None)]
