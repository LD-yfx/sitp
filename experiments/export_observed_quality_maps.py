#!/usr/bin/python3
"""Export cumulative maps from actual module-one CSV; never feed them to Nav2."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from quality_localization_benchmark.campaign import collect_results
from quality_aware_navigation.grid import load_module_one


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign', action='append', default=[]); parser.add_argument('--trial',action='append',default=[]); parser.add_argument('--output', required=True)
    args = parser.parse_args(); output = Path(args.output).resolve(); output.mkdir(parents=True, exist_ok=False)
    source = Path(__file__).resolve().parents[1]/'ros2_ws/src/localization_quality/scripts/generate_quality_grid.py'
    records = []; sources=[]
    if not args.campaign and not args.trial:parser.error('Provide a campaign or recorded trial')
    for campaign in args.campaign:
        root=Path(campaign).resolve();plan,runs,partial=collect_results(root)
        for run in plan['runs']:
            if run['run_id'] in runs and runs[run['run_id']].get('valid_evidence'):
                sources.append((run['run_id'],root/'runs'/run['run_id']/'artifacts/module_one.csv'))
    for trial in args.trial:
        directory=Path(trial).resolve();result=json.loads((directory/'result.json').read_text())
        if result.get('valid_evidence') is not True:raise ValueError('Actual valid trial required')
        sources.append((result['run_id'],directory/'module_one.csv'))
    for identifier,path in sources:
        target=output/identifier
        subprocess.run([sys.executable,str(source),str(path),str(target),'--resolution','.2'],check=True,stdout=subprocess.DEVNULL)
        grid=load_module_one(target/'quality_grid.csv')
        records.append(dict(run_id=identifier,source=str(path),map=str(target),frame=grid.spec.frame,
                            known_cells=int(grid.known.sum()),total_cells=grid.known.size))
    (output/'collection.json').write_text(json.dumps(dict(scope='offline cumulative actual sensor-derived quality at estimated poses',
        online_use=False, statistics_difference='online navigation used a 10-second window; these exports accumulate the whole recorded run',
        artificial_quality_values=False, maps=records), indent=2)+'\n')
    print(json.dumps(dict(output=str(output), maps=len(records))))


if __name__ == '__main__':main()
