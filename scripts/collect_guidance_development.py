#!/usr/bin/python3
"""Record the 24 fixed-route development runs and refit a separate candidate model."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
from run_guidance_matrix import ROOT, SRC, CONDITIONS, batch


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--workers', type=int, default=3, choices=range(1, 7))
    args = p.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    jobs = [(f'fixed_{s}_{c}_{int(y*10)}', 'dev_asymmetric', c, s, 'geometric',
             ['--survey-via', '0', str(y)])
            for s in range(91, 94) for c in CONDITIONS for y in (-2.5, 2.5)]
    runs = sorted(batch(root, jobs, args.workers))
    folders = [SRC/name for name in ('quality_aware_navigation', 'quality_localization_benchmark')]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, folders)))
    subprocess.run([sys.executable, '-m', 'quality_localization_benchmark.train_horizons',
                    '--output', root/'candidate.json', *runs], cwd=ROOT, env=env, check=True)


if __name__ == '__main__':
    main()
