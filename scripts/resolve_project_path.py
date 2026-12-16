#!/usr/bin/python3
"""Resolve historical paths without rewriting experiment records."""
import argparse
import json
from pathlib import Path


def resolve(path, project):
    path = Path(path).expanduser().absolute()
    project = Path(project).resolve()
    config = json.loads((project / 'relocation_paths.json').read_text())
    mapping = dict(config['mappings'])
    if 'project_root' in config:
        mapping.setdefault(config['project_root'], '.')
    # A specific experiment may have moved independently of its parent.
    for before in sorted(mapping, key=lambda name: len(Path(name).parts), reverse=True):
        if path.is_relative_to(before):
            current = project / mapping[before] / path.relative_to(before)
            if current.exists():
                return current
            restored = project / 'archive/restored'
            if path.is_relative_to(config['project_root']):
                previous = restored / path.relative_to(config['project_root'])
                if previous.exists():
                    return previous
            if current.is_relative_to(project / 'results'):
                return restored / 'module 2/module_two' / current.relative_to(project)
            return current
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    args = parser.parse_args()
    path = resolve(args.path, Path(__file__).resolve().parents[1])
    if not path.exists():
        parser.error('Resolved path does not exist: ' + str(path))
    print(path)


if __name__ == '__main__':
    main()
