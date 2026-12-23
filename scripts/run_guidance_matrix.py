#!/usr/bin/python3
"""Reproducible, isolated supplementary benchmark outside the v2 registry."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/'ros2_ws/src'
BENCH = SRC/'quality_localization_benchmark'
sys.path[:0] = [str(BENCH), str(SRC/'quality_aware_navigation')]
from quality_localization_benchmark.build_survey import build
from quality_localization_benchmark.forecast_evidence import automatic_lines

MAPS = ('fork_equal', 'fork_detour')
CONDITIONS = ('normal', 'laser', 'visual', 'combined')
SEEDS = (111, 112, 113)
METHODS = ('geometric', 'online', 'auto_map', 'auto_live', 'auto')
MODEL = ROOT/'models/amcl_v1/amcl_quality.yaml'


def freeze(path, content):
    data = json.dumps(content, sort_keys=True, indent=2, allow_nan=False)+'\n'
    if path.exists():
        if data != path.read_text():
            raise ValueError(f'changed frozen input {path}')
    else:
        with path.open('x') as stream:
            stream.write(data)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs():
    paths = [MODEL, Path(__file__).resolve()]
    for package in (BENCH, SRC/'quality_aware_navigation'):
        paths.extend(p for p in package.rglob('*') if p.is_file() and
                     p.suffix in ('.py', '.pgm', '.json', '.sdf', '.yaml') and
                     'test' not in p.parts and '__pycache__' not in p.parts)
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def run(root, job, domain):
    name, world, condition, seed, mode, extra = job
    for attempt in range(3):
        dest = root/(name if not attempt else f'{name}_retry{attempt}')
        args = ['bash', 'scripts/run_research_native.sh', 'benchmark_runner', '--map-id', world,
                '--condition', condition, '--seed', str(seed), '--fusion', 'amcl_mlp',
                '--model-path', str(MODEL), '--output', str(dest), '--no-bag',
                '--ros-domain', str(domain), '--gazebo-port', str(11600+domain),
                '--startup-timeout', '50', '--wall-timeout', '150',
                '--method', 'geometric' if mode == 'geometric' else 'full', *extra]
        if mode not in ('geometric', 'online'):
            args.extend(['--forward-mode', mode])
        if mode == 'auto' and '--survey-path' not in extra:
            args.extend(['--survey-path', str(root/(world+'.json'))])
        if not dest.exists() and not dest.with_suffix('.log').exists():
            with dest.with_suffix('.log').open('x') as log:
                subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT, check=False)
        if not (dest/'result.json').is_file():
            raise RuntimeError(f'incomplete output, inspect {dest}')
        result = json.loads((dest/'result.json').read_text())
        print(dest.name, result['valid_evidence'], result['success'], result.get('exception'), flush=True)
        # Only retry infrastructure failures before any navigation.
        if result['valid_evidence'] or result['leg_actions'] or any(t is not None for t in result.get('mission_interval', [])):
            break
    return dest


def batch(root, jobs, workers):
    def worker(index):
        return [run(root, job, 81+index) for job in jobs[index::workers]]
    with ThreadPoolExecutor(workers) as pool:
        return sum(pool.map(worker, range(workers)), [])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--workers', type=int, default=3, choices=range(1, 7))
    args = p.parse_args()
    root = args.output.resolve()
    root.mkdir(exist_ok=True, parents=True)
    survey, matrix = [], []
    for world in MAPS:
        folder = BENCH/'guidance_worlds'/world
        net = automatic_lines(folder, json.loads((folder/'metadata.json').read_text()))
        if len(net['paths']) != 2:
            raise ValueError('two independent survey corridors required')
        for i, line in enumerate(net['paths']):
            via = line[len(line)//2]
            for seed in (101, 102, 103):
                survey.append((f'survey_{world}_{i}_{seed}', world, 'normal', seed,
                               'geometric', ['--survey-via', *map(str, via)]))
    for world, condition, seed, mode in itertools.product(MAPS, CONDITIONS, SEEDS, METHODS):
        matrix.append((f'test_{world}_{condition}_{seed}_{mode}', world, condition, seed, mode, []))
    random.Random(742).shuffle(matrix)
    freeze(root/'design.json', dict(inputs=inputs(), survey=survey, matrix=matrix,
                                    retries='up to two pre-mission infrastructure failures'))
    dirs = batch(root, survey, args.workers)
    for world in MAPS:
        path = root/(world+'.json')
        prior = build(BENCH/'guidance_worlds'/world, sorted(d for d in dirs if world in d.name), 30)
        if path.exists():
            prior['expires'] = json.loads(path.read_text())['expires']
        freeze(path, prior)
    freeze(root/'frozen.json', {name: digest(root/(name+'.json')) for name in (*MAPS, 'design')})
    batch(root, matrix, args.workers)


if __name__ == '__main__':
    main()
