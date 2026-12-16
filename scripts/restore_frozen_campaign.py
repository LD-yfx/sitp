#!/usr/bin/python3
"""Restore and verify a frozen source/runtime/config cohort at a new local path.

No experiment starts here. Generated run_one.sh preserves the selected case's
conditions and model bytes; its new run remains separate from original evidence.
Stock AMCL is stochastic: saved metrics are reproducible from records, while a
new navigation run need not be bit-identical.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shlex
import tarfile


def sha(path):
    d=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):d.update(block)
    return d.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--campaign',required=True)
    p.add_argument('--output',required=True);p.add_argument('--run-id');args=p.parse_args()
    root=Path(args.campaign).resolve();out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    plan=json.loads((root/'manifest.json').read_text())
    destinations=dict(runtime=out/'ros2_ws/install',code=out/'ros2_ws/src',config=out/'config',maps=out/'maps',protocol=out/'protocol')
    verified={}
    for category,record in plan['artifact_archives'].items():
        archive=root/record['path']
        if sha(archive)!=record['sha256']:raise ValueError('Archive checksum mismatch: '+category)
        destination=destinations[category];destination.mkdir(parents=True,exist_ok=False)
        with tarfile.open(archive,'r:gz') as stream:
            for member in stream:
                relative=PurePosixPath(member.name)
                if relative.is_absolute() or '..' in relative.parts or not member.isfile():raise ValueError('Only regular relative snapshot files are accepted')
                target=destination/str(relative);target.parent.mkdir(parents=True,exist_ok=True)
                payload=stream.extractfile(member)
                with target.open('xb') as sink:
                    while True:
                        chunk=payload.read(1024*1024)
                        if not chunk:break
                        sink.write(chunk)
                target.chmod(member.mode)
        expected=plan['artifacts'][category]['files']
        for name,item in expected.items():
            target=destination/name
            if not target.is_file() or target.stat().st_size!=item['bytes'] or sha(target)!=item['sha256']:
                raise ValueError('Snapshot member mismatch: '+category+'/'+name)
        verified[category]=dict(files=len(expected),archive_sha256=record['sha256'])
    selected=args.run_id or plan['runs'][0]['run_id']
    if selected not in {r['run_id'] for r in plan['runs']}:raise ValueError('Run ID not in frozen matrix')
    request=json.loads((root/'runs'/selected/'request.json').read_text());command=request['command'].copy()
    for flag,value in [('--output',str(out/'new_run')),('--run-id',selected+'__restored'),('--ros-domain','90'),('--gazebo-port','11590')]:
        command[command.index(flag)+1]=value
    if '--model-path' in command:command[command.index('--model-path')+1]=str(out/'config/amcl_quality.yaml')
    script='#!/usr/bin/env bash\nset -eo pipefail\nsource /opt/ros/humble/setup.bash\nsource '+shlex.quote(str(out/'ros2_ws/install/setup.bash'))+'\nexport PATH=/usr/bin:/bin:$PATH\nexec '+shlex.join(command)+'\n'
    (out/'run_one.sh').write_text(script);(out/'run_one.sh').chmod(0o755)
    (out/'restoration.json').write_text(json.dumps(dict(original_campaign=str(root),frozen_sha256=plan['frozen_sha256'],verified=verified,selected_case=selected,new_run_command=command,original_files_unchanged=True),indent=2)+'\n')
    print(json.dumps(dict(output=str(out),verified=verified,run_script=str(out/'run_one.sh'))))


if __name__=='__main__':main()
