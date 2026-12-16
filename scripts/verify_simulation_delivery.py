#!/usr/bin/python3
"""Verify delivery archives and every archived source/raw-data/runtime file."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile


def digest(stream):
    d=hashlib.sha256()
    for block in iter(lambda:stream.read(1024*1024),b''):d.update(block)
    return d.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--delivery',required=True)
    p.add_argument('--project-manifest',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();root=Path(args.delivery);manifest_path=Path(args.project_manifest)
    project=json.loads(manifest_path.read_text());artifacts=json.loads((root/'artifacts.json').read_text())['artifacts']
    verified=[]
    for record in artifacts:
        path=root/Path(record['path']).name
        with path.open('rb') as stream:actual=digest(stream)
        if actual!=record['sha256'] or path.stat().st_size!=record['bytes']:raise ValueError('Artifact checksum mismatch: '+str(path))
        verified.append(dict(file=path.name,sha256=actual,bytes=path.stat().st_size))
    reports=[]
    for name,inventory in [('source_and_results.tar.gz',project['files']),
                           ('native_ros_install.tar.gz',json.loads((root/'native_runtime_sha256.json').read_text())['files'])]:
        seen=set();extra=[]
        with tarfile.open(root/name,'r:gz') as stream:
            for member in stream:
                if not member.isfile():raise ValueError('Non-file archive entry: '+member.name)
                actual=digest(stream.extractfile(member));record=inventory.get(member.name)
                if record is None:
                    if Path(member.name).name=='sha256_manifest.json' and actual==hashlib.sha256(manifest_path.read_bytes()).hexdigest():
                        extra.append(member.name);continue
                    raise ValueError('Unlisted archived file: '+member.name)
                if member.size!=record['bytes'] or actual!=record['sha256']:raise ValueError('Archived file mismatch: '+member.name)
                if member.name in seen:raise ValueError('Duplicate archived file: '+member.name)
                seen.add(member.name)
        if seen!=set(inventory):raise ValueError('Archive missing indexed files')
        reports.append(dict(archive=name,verified_files=len(seen),self_manifest_entries=extra,missing=0,mismatches=0))
    with Path(args.output).open('x') as stream:json.dump(dict(passed=True,artifacts=verified,archive_contents=reports),stream,indent=2);stream.write('\n')
    print(json.dumps(dict(passed=True,archives=reports)))


if __name__=='__main__':main()
