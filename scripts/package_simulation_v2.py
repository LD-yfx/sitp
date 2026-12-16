#!/usr/bin/python3
"""Archive current source/evidence and optional native core build; no experiment claims."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tarfile


def sha256(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def files(root, excluded_roots=()):
    root=Path(root).resolve()
    excluded={'.git','__pycache__','.pytest_cache','build','log'}
    blocked=tuple(Path(p).resolve() for p in excluded_roots)
    def allowed(path):return not any(path.is_relative_to(p) for p in blocked)
    result=[]
    for directory,subdirs,names in os.walk(root):
        base=Path(directory)
        subdirs[:]=sorted(d for d in subdirs if d not in excluded and allowed(base/d))
        result.extend(base/name for name in sorted(names) if (base/name).is_file() and allowed(base/name))
    return sorted(result)


def project_files(project, output):
    # Keep large historical bundles and generated workspaces on disk, while
    # preventing an in-project release from recursively archiving itself.
    excluded = [output, project/'ros2_ws/install', project/'results/local_runs']
    excluded.extend(project/name for name in ('archive', 'archives', 'local_artifacts', 'runtime',
                                               'local_runs', 'module 2', '.venv', 'venv'))
    return [p for p in files(project, excluded) if not p.is_symlink() and
            not p.name.startswith('.env')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--native-install')
    parser.add_argument('--evidence-root', help='New evidence directory receiving its own checksum manifest')
    parser.add_argument('--runtime-scope', choices=('core', 'full'), default='core')
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    evidence = Path(args.evidence_root).resolve() if args.evidence_root else project/'results/release'
    output = Path(args.output).resolve()
    if project == output or project.is_relative_to(output):
        raise ValueError('Archive output cannot be the project root or its ancestor')
    output.mkdir(parents=True, exist_ok=False)
    evidence.mkdir(parents=True,exist_ok=True)
    manifest = evidence/'sha256_manifest.json'
    if manifest.exists():
        raise FileExistsError('Preserve the existing checksum manifest; select a new evidence directory')
    inventory = {str(p.relative_to(project)): dict(bytes=p.stat().st_size, sha256=sha256(p))
                 for p in project_files(project,output) if p != manifest}
    manifest.write_text(json.dumps(dict(scope='active source and published results; historical archive distributed separately',
        excludes=['.git', '__pycache__', '.pytest_cache', 'build', 'log', 'sha256_manifest.json (self)', 'archive/', 'archives/', 'ros2_ws/install/', 'local_runs/', 'results/local_runs/', 'legacy aliases', 'virtual environments', 'local_artifacts/', 'runtime/', 'current output directory'],
        files=inventory), ensure_ascii=False, indent=2)+'\n')
    artifacts = []
    runtime_name = 'native_ros_install.tar.gz' if args.runtime_scope == 'full' else 'native_core_install.tar.gz'
    for name, root in [('source_and_results.tar.gz', project)]+(
            [(runtime_name, Path(args.native_install).resolve())] if args.native_install else []):
        with tarfile.open(output/name, 'x:gz', dereference=True, compresslevel=3) as archive:
            for path in (project_files(project,output) if root==project else files(root)):
                archive.add(path, arcname=str(path.relative_to(root)), recursive=False)
        artifacts.append(dict(path=str(output/name), sha256=sha256(output/name), bytes=(output/name).stat().st_size))
    if args.native_install:
        native=Path(args.native_install).resolve()
        native_manifest=output/'native_runtime_sha256.json'
        native_manifest.write_text(json.dumps(dict(scope=args.runtime_scope,files={str(p.relative_to(native)):dict(bytes=p.stat().st_size,sha256=sha256(p)) for p in files(native)}),indent=2)+'\n')
        artifacts.append(dict(path=str(native_manifest),sha256=sha256(native_manifest),bytes=native_manifest.stat().st_size))
    (output/'artifacts.json').write_text(json.dumps(dict(artifacts=artifacts,
        runtime_scope=args.runtime_scope,
        caveat='Installed binaries require their recorded system ROS dependencies. Scientific completion is determined by the accompanying per-run evidence and acceptance report.'),indent=2)+'\n')
    print(json.dumps(artifacts, indent=2))


if __name__ == '__main__':
    main()
