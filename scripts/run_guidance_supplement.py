#!/usr/bin/python3
"""Original development map and dynamic checks, separate from the held-out matrix."""
import argparse
import os
from pathlib import Path
import subprocess

from run_guidance_matrix import ROOT, run, freeze, inputs
from quality_localization_benchmark.worlds import LAYOUTS, write_worlds


def development_plan():
    original = dict(LAYOUTS['dev_asymmetric'])
    original.pop('calibration_waypoints')
    jobs = [(f'dev_original_{seed}_{mode}', 'dev_original', 'normal', seed, mode, [])
            for seed in (121, 122, 123) for mode in ('geometric', 'auto_live')]
    jobs.extend((scenario, 'test_ring', 'normal', 121, 'auto_live', ['--scenario', scenario])
                for scenario in ('partial_block', 'full_block', 'sensor_recovery'))
    return dict(dev_original=original), jobs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    root = args.output.resolve()
    root.mkdir(exist_ok=True, parents=True)
    ws = root/'ros2_ws'
    os.environ['SITP_RESEARCH_WS'] = str(ws)
    layouts, jobs = development_plan()
    freeze(root/'design.json', dict(inputs=inputs(), layouts=layouts, jobs=jobs))
    with (root/'build.log').open('a') as stream:
        subprocess.run(['bash', 'scripts/build_research_native.sh'], cwd=ROOT,
                       stdout=stream, stderr=subprocess.STDOUT, check=True)
    # Install the development layout only in this supplementary workspace.
    target = ws/'install/quality_localization_benchmark/share/quality_localization_benchmark'
    write_worlds(target/'guidance_worlds', layouts)
    for job in jobs:
        folder = root/job[0]
        if folder.exists() and not (folder/'result.json').exists():
            if not (folder/'manifest.json').exists():
                raise ValueError('no evidence for interrupted supplementary trial')
            job = (job[0]+'_recovery', *job[1:])
        run(root, job, 89)


if __name__ == '__main__':
    main()
