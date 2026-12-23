"""Build a forecast input from independent benchmark --survey-via runs."""
import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

from quality_aware_navigation.forecast import occupancy_digest
from quality_aware_navigation.grid import GridSpec
from quality_aware_navigation.survey import merge_survey, survey_cells


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(world, directories, days, base=None, *, condition='normal'):
    if condition not in ('normal', 'laser') or (base and base.get('condition', 'normal') != condition):
        raise ValueError('incompatible survey condition')
    import cv2
    meta = json.loads((world/'metadata.json').read_text())
    occ = GridSpec(meta['width'], meta['height'], meta['resolution'], *meta['origin'])
    spec = GridSpec(meta['quality_width'], meta['quality_height'], meta['quality_resolution'], *meta['origin'])
    # The benchmark world generator writes bottom-up maps as top-down PGM.
    pixels = cv2.imread(str(world/'map.pgm'), cv2.IMREAD_GRAYSCALE)
    if pixels is None or pixels.shape != occ.shape or not np.isin(pixels, [0, 254]).all():
        raise ValueError('expected unmodified binary benchmark map')
    fingerprint = occupancy_digest(np.where(pixels[::-1] == 0, 100, 0))
    runs = []
    model_ids = set()
    for directory in directories:
        manifest = json.loads((directory/'manifest.json').read_text())
        result = json.loads((directory/'result.json').read_text())
        legs = result['leg_actions']
        if (not result['valid_evidence'] or not result['success'] or
                manifest['method'] != 'geometric' or manifest['condition'] != condition or
                not manifest['arguments'].get('survey_via') or manifest['metadata'] != meta or
                manifest['run_id'] != result['run_id'] or len(legs) != 4 or
                [leg['goal'] for leg in legs] != manifest['planned_waypoints']):
            raise ValueError(f'invalid independent survey: {directory}')
        for name in ('map.pgm', 'map.yaml', 'metadata.json', condition+'.json'):
            if manifest['inputs_sha256'][f"{world.resolve().parent.name}/{meta['map_id']}/{name}"] != digest(world/name):
                raise ValueError('changed survey map')
        model_ids.add((manifest['model_report'] or {}).get('model_sha256', 'rule'))
        path = directory/'module_one.csv'
        with path.open() as stream:
            rows = list(csv.DictReader(stream))
        run = dict(run_id=manifest['run_id'], via=manifest['arguments']['survey_via'],
                   csv_sha256=digest(path), manifest_sha256=digest(directory/'manifest.json'))
        for name, i in [('outbound', 0), ('return', 2)]:
            run[name] = survey_cells(spec, rows, legs[i]['mission_start'], legs[i+1]['mission_end'])
            if not run[name]:
                raise ValueError(f'no usable {name} rows: {directory}')
        runs.append(run)
    if (len(runs) < (1 if base else 2) or len(model_ids) != 1 or len({r['csv_sha256'] for r in runs}) != len(runs)
            or len({r['run_id'] for r in runs}) != len(runs) or days <= 0):
        raise ValueError('require independent surveys, one model and positive validity')
    addition = dict(schema='directional_survey_v1', model_id=model_ids.pop(), map_id=meta['map_id'],
                expires=(datetime.now(timezone.utc)+timedelta(days=days)).isoformat(),
                occupancy=asdict(occ), quality=asdict(spec), occupancy_digest=fingerprint, runs=runs)
    if condition != 'normal':
        addition['condition'] = condition
    return merge_survey(base, addition) if base else addition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--world', type=Path, required=True)
    parser.add_argument('--append-to', type=Path)
    parser.add_argument('--days', type=int, default=30)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('directories', type=Path, nargs='+')
    args = parser.parse_args()
    survey = build(args.world, args.directories, args.days,
                   json.loads(args.append_to.read_text()) if args.append_to else None)
    with args.output.open('x') as stream:
        json.dump(survey, stream, allow_nan=False)
