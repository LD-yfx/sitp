"""Dynamic service-arming time is part of the captured mission, before goals."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiments'))
from recorded_interval import episode_interval


def test_dynamic_bounds_are_not_shifted_to_first_goal():
    saved=dict(scenario='full_block',mission_seconds=5.2,leg_actions=[dict(mission_start=10.)],
               dynamic_summary=dict(mission_interval=[9.8,15.]))
    assert episode_interval(saved)[:2]==(9.8,15.)


def test_dynamic_missing_or_inconsistent_bounds_fail_explicitly():
    saved=dict(scenario='full_block',mission_seconds=5.2,leg_actions=[dict(mission_start=10.)])
    with pytest.raises(ValueError):episode_interval(saved)
    saved['mission_interval']=[9.8,15.2]
    with pytest.raises(ValueError):episode_interval(saved)


def test_static_legacy_and_explicit_new_bounds_remain_supported():
    saved=dict(mission_seconds=5.,leg_actions=[dict(mission_start=10.)])
    assert episode_interval(saved)[:2]==(10.,15.)
    saved['mission_interval']=[10.,15.]
    assert episode_interval(saved)[2]=='result.mission_interval'
