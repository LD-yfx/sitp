#!/usr/bin/python3
"""Freeze the full 72-case exposure supplement without fitting or running it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('base-workspace','workspace','model-path','output'):p.add_argument('--'+key,required=True)
    args=p.parse_args();base=Path(args.base_workspace).resolve();ws=Path(args.workspace).resolve()
    output=Path(args.output).resolve();model=Path(args.model_path).resolve()
    if ws.exists() or output.exists():raise FileExistsError('Use a new workspace and campaign directory')
    ws.mkdir(parents=True);(ws/'src').mkdir();(ws/'install').mkdir()
    for name in ('src','install'):
        subprocess.run(['rsync','-a','--exclude','__pycache__','--exclude','.pytest_cache',str(base/name)+'/',str(ws/name)+'/'],check=True)
    worlds=ws/'src/quality_localization_benchmark/worlds'
    metadata=json.loads((worlds/'test_corridors/metadata.json').read_text())
    for condition in ('visual','laser','combined'):
        path=worlds/'test_corridors'/(condition+'.json');data=json.loads(path.read_text())
        data['zones'][0]['bounds']=metadata['bounds'];data['zones'][0]['name']='fixed_full_map_measurement_degradation'
        path.write_text(json.dumps(data,indent=2)+'\n')
    manifest=json.loads((worlds/'manifest.json').read_text())
    manifest['sha256']={str(p.relative_to(worlds)):hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted(worlds.rglob('*')) if p.is_file() and p.name!='manifest.json'}
    manifest['variant']='corridors_exposure_v1';(worlds/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    output.parent.mkdir(parents=True,exist_ok=True);protocol=output.parent/(output.name+'_protocol.md')
    protocol.write_text('''# Frozen exposure supplement

72 additional test_corridors cases: seeds103/104/105, visual/laser/combined,
all eight frozen static methods. This is separate from the 243 primary cases.
Change only the measurement zone bounds to the existing map bounds. Retain the
original sigma=.08, dropout=.45, blur=9, exposure=.35 as applicable. Same world,
map, fixed goals, MLP, cost and navigation parameters; no fitting on any test.
Keep all outcomes. Startup-only infrastructure faults may restart once; algorithm
failures cannot restart. Check faulted-frame exposure in every recorded case.

Model SHA-256: '''+hashlib.sha256(model.read_bytes()).hexdigest()+'\n')
    shell='set -e; source /opt/ros/humble/setup.bash; source "$1/install/setup.bash"; cd "$1"; shift; export PATH=/usr/bin:/bin:$PATH; exec "$@"'
    subprocess.run(['bash','-c',shell,'_',str(ws),'colcon','build','--packages-select','quality_localization_benchmark','--executor','sequential'],check=True)
    freeze=['/usr/bin/python3','-m','quality_localization_benchmark.campaign','freeze','--phase','test',
        '--matrix-profile','corridors_exposure_v1','--output',str(output),'--runtime-root',str(ws/'install'),
        '--code-root',str(ws/'src'),'--config-root',str(model.parent),'--maps-root',str(worlds),
        '--protocol-root',str(protocol),'--workers','2','--ros-domain','91','--gazebo-port','11591',
        '--process-timeout-seconds','7200','--runner-command-json',json.dumps(['/usr/bin/python3','-m',
            'quality_localization_benchmark.runner','--fusion','amcl_mlp','--model-path',str(model)])]
    subprocess.run(['bash','-c',shell,'_',str(ws),*freeze],check=True)
    print(json.dumps(dict(workspace=str(ws),campaign=str(output),cases=72)))


if __name__=='__main__':main()
