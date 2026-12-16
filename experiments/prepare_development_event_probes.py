#!/usr/bin/python3
"""Register supplementary development coverage probes before collecting outcomes."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model-path',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    model_hash=hashlib.sha256(Path(args.model_path).read_bytes()).hexdigest()
    for scenario,release,rect,name in [('partial_block',28.,[-.15,.15,-3.8,-1.2],'development_detour_execution_plan.json'),
                                      ('full_block',70.,[-.15,.15,-3.8,3.8],'development_full_block_plan.json')]:
        plan=dict(scope='additional development mechanism demonstration; excluded from 243 formal runs and test parameter selection',
            map_id='dev_asymmetric',seed=0,methods=['geometric','linear','full'],fusion='amcl_mlp',
            model_sha256=model_hash,scenario=scenario,
            events=[dict(kind='spawn_obstacle',offset_sec=8.,rectangles=[rect]),dict(kind='delete_obstacle',offset_sec=release)],
            reason='Fixed development-route physical event coverage; no model, scoring, mapping or controller tuning.')
        with (out/name).open('x') as stream:json.dump(plan,stream,indent=2);stream.write('\n')


if __name__=='__main__':main()
