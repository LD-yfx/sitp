"""Supplementary probes cannot silently alter held-out formal event conditions."""
import copy
import pytest
from quality_localization_benchmark.dynamics import make_development_config, make_dynamic_config
from quality_localization_benchmark.dynamic_evaluation import summarize_dynamic_episode


def inputs():
    metadata=dict(split='development',map_id='dev_asymmetric',bounds=[-6,6,-4,4],start=[-4.6,0.,0.])
    plan=dict(scope='additional development mechanism probe',map_id='dev_asymmetric',seed=0,
              scenario='full_block',events=[dict(offset_sec=8.,rectangles=[[-.15,.15,-3.8,3.8]]),dict(offset_sec=70.)])
    return plan, metadata


def test_registered_development_probe_has_independent_geometry_and_reachability_check():
    plan, metadata = inputs(); config = make_development_config(plan, metadata, 0)
    assert config['release_offset_sec'] == 70.
    assert config['spawn_safety']['clearance_margin_m'] > .9
    assert config['sensor_environment']['events'] == []
    with pytest.raises(ValueError):make_dynamic_config('full_block',metadata,0)


def test_held_out_map_cannot_be_used_as_a_development_probe():
    plan, metadata = inputs();metadata['split'] = 'test'
    with pytest.raises(ValueError):make_development_config(plan,metadata,0)
    plan, metadata = inputs()
    with pytest.raises(ValueError):make_development_config(plan,metadata,100)
    plan['events'][0]['rectangles'] = [[-4.7,-4.5,-.1,.1]]
    with pytest.raises(ValueError):make_development_config(plan,metadata,0)


def test_long_development_closure_keeps_original_half_second_event_gate():
    state=dict(scenario='full_block',epoch=0.,valid_evidence=True,invalid_reasons=[],
        scheduled_activation_ros=8.,scheduled_release_ros=70.,rectangles=[[-.15,.15,-3.8,3.8]],
        events=[dict(kind='spawn_obstacle',offset_sec=8.,success=True,requested_ros=8.,succeeded_ros=8.1),
                dict(kind='delete_obstacle',offset_sec=70.,success=True,requested_ros=70.,succeeded_ros=70.1)])
    truth=[dict(t=i*.02,x=-2.,y=0.,yaw=0.) for i in range(4001)]
    result=summarize_dynamic_episode(state,truth,[],0.,80.,dict(rectangles=[],robot_collision_radius=.31))
    assert result['event_timing_valid']
    assert result['obstacle_timing']['confirmed_presence_interval'] == [8.1,70.]
    bad=copy.deepcopy(state);bad['events'][1]['succeeded_ros']=70.7
    assert not summarize_dynamic_episode(bad,truth,[],0.,80.,dict(rectangles=[],robot_collision_radius=.31))['event_timing_valid']
