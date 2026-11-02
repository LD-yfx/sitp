"""Physical event transaction safety: source time and mandatory resume cleanup."""
from concurrent.futures import Future
from types import SimpleNamespace
import pytest
from quality_localization_benchmark.dynamics import EventSchedule, PausedGazeboMutation


def transaction():
    config = dict(scenario='partial_block', map_id='test_ring', model_name='barrier',
                  rectangles=[[0, 1, 0, 1]], activation_offset_sec=8., release_offset_sec=28.)
    schedule = EventSchedule(config); schedule.start(1.); schedule.requested(0, 9.04)
    phases = []; futures = []; wall = [0.]; source = [9.04]
    def request(phase):
        phases.append(phase); future = Future(); futures.append(future); return future
    work = PausedGazeboMutation(schedule, 0, request, lambda: source[0], lambda: wall[0])
    return schedule, work, phases, futures, wall, source


def test_mutation_wall_duration_does_not_advance_source_or_relax_gate():
    schedule, work, phases, futures, wall, source = transaction()
    futures[-1].set_result(SimpleNamespace()); assert not work.poll()
    wall[0] = 3.9
    futures[-1].set_result(SimpleNamespace(success=True, status_message='entity inserted'))
    assert not work.poll(); futures[-1].set_result(SimpleNamespace()); assert work.poll()
    assert phases == ['pause', 'mutate', 'resume']
    assert schedule.events[0]['response_lateness_sec'] == pytest.approx(.04)
    assert schedule.state(source[0])['valid_evidence']
    assert schedule.history[-2]['elapsed_wall_sec'] == 3.9


def test_mutation_timeout_always_requests_resume_and_invalidates_event():
    schedule, work, phases, futures, wall, source = transaction()
    futures[-1].set_result(SimpleNamespace()); work.poll(); wall[0] = 5.1; work.poll()
    assert phases == ['pause', 'mutate', 'resume']
    futures[-1].set_result(SimpleNamespace()); assert work.poll()
    assert schedule.events[0]['success'] is False
    assert not schedule.state(source[0])['valid_evidence']


def test_pause_timeout_still_unpauses_unknown_effect():
    schedule, work, phases, futures, wall, source = transaction()
    wall[0] = 5.1; work.poll()
    assert phases == ['pause', 'resume']
    futures[-1].set_result(SimpleNamespace()); work.poll()
    assert schedule.events[0]['success'] is False


def test_resume_timeout_cannot_claim_complete_or_hide_failure():
    schedule, work, phases, futures, wall, source = transaction()
    futures[-1].set_result(SimpleNamespace()); work.poll()
    futures[-1].set_result(SimpleNamespace(success=True, status_message='inserted')); work.poll()
    wall[0] = 5.1; assert work.poll()
    assert 'physics_resume_not_confirmed' in schedule.invalid_reasons
    assert schedule.events[0]['success'] is False


def test_clock_advancing_past_gate_still_invalidates_physical_success():
    schedule, work, phases, futures, wall, source = transaction()
    futures[-1].set_result(SimpleNamespace()); work.poll()
    futures[-1].set_result(SimpleNamespace(success=True, status_message='inserted')); work.poll()
    source[0] = 9.7; futures[-1].set_result(SimpleNamespace()); work.poll()
    assert 'late_response_0' in schedule.invalid_reasons
