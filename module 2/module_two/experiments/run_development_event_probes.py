#!/usr/bin/python3
"""Run six preregistered supplementary physical development probes, separately.

Uses the standard independent runner and fixed plans. No parameter fitting or
outcome-selected retry occurs. Each existing result is hash-checked on resume.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True)
    p.add_argument('--model-path');p.add_argument('--wait-for-campaign');args=p.parse_args();root=Path(args.root)
    if args.wait_for_campaign:
        campaign=Path(args.wait_for_campaign);plan=json.loads((campaign/'manifest.json').read_text())
        while not all((campaign/'runs'/run['run_id']/'execution.json').exists() for run in plan['runs']):time.sleep(2)
    out=root/'development_event_probes';out.mkdir(exist_ok=True)
    records=[]
    for name in ('development_detour_execution_plan.json','development_full_block_plan.json'):
        plan_path=root/name;plan=json.loads(plan_path.read_text())
        for method in plan['methods']:
            identifier='development__'+plan['scenario']+'__'+method;trial=out/identifier
            command=['/usr/bin/python3','-m','quality_localization_benchmark.runner','--map-id',plan['map_id'],
                '--phase','smoke','--scenario',plan['scenario'],'--development-event-plan',str(plan_path),
                '--method',method,'--fusion','amcl_mlp','--model-path',str(Path(args.model_path) if args.model_path else root/'model_v1/amcl_quality.yaml'),
                '--seed',str(plan['seed']),'--run-id',identifier,'--output',str(trial),
                '--ros-domain','89','--gazebo-port','11589']
            seal=out/(identifier+'.seal.json');result=trial/'result.json'
            if seal.exists():
                record=json.loads(seal.read_text())
                if record['result_sha256']!=sha(result):raise ValueError('Probe result changed')
            else:
                (out/(identifier+'.request.json')).write_text(json.dumps(dict(command=command,
                    plan_sha256=sha(plan_path),scope=plan['scope']),indent=2)+'\n')
                with (out/(identifier+'.stdout.log')).open('x') as stream:
                    code=subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT).returncode
                record=dict(run_id=identifier,returncode=code,result_path=str(result),
                            result_sha256=sha(result) if result.exists() else None,scope=plan['scope'])
                seal.write_text(json.dumps(record,indent=2)+'\n')
            records.append(record);print(json.dumps(record),flush=True)
            (out/'index.json').write_text(json.dumps(dict(formal_matrix_member=False,runs=records),indent=2)+'\n')


if __name__=='__main__':main()
