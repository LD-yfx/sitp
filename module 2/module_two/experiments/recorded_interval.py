"""Read captured mission bounds; never infer dynamic start from the first goal."""
import json
import math
from pathlib import Path


def episode_interval(saved, directory=None):
    interval=saved.get('mission_interval');source='result.mission_interval'
    if interval is None and directory is not None and (Path(directory)/'mission_interval.json').is_file():
        interval=json.loads((Path(directory)/'mission_interval.json').read_text())['mission_interval'];source='mission_interval.json'
    if interval is None:
        interval=(saved.get('dynamic_summary') or {}).get('mission_interval');source='captured_dynamic_summary.mission_interval'
    if interval is None:
        if saved.get('scenario'):raise ValueError('Dynamic mission has no captured bounds; first goal is not its start')
        legs=saved.get('leg_actions') or []
        if not legs or saved.get('mission_seconds') is None:raise ValueError('No mission interval')
        start=min(x['mission_start'] for x in legs);interval=[start,start+saved['mission_seconds']]
        source='static_first_goal_and_captured_duration'
    if (not isinstance(interval,(list,tuple)) or len(interval)!=2 or
        any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in interval) or
        interval[1]<=interval[0]):raise ValueError('Invalid recorded mission bounds')
    if saved.get('mission_seconds') is not None and abs(interval[1]-interval[0]-saved['mission_seconds'])>1.e-6:
        raise ValueError('Captured mission bounds and duration disagree')
    return interval[0],interval[1],source
