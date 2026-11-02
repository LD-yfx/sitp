#!/usr/bin/python3
"""Resolve original absolute paths in immutable experiment records after a move."""
import argparse
import json
from pathlib import Path


def resolve(path,project):
    path=Path(path).expanduser().absolute()
    mapping=json.loads((project/'relocation_paths.json').read_text())['mappings']
    for before,after in sorted(mapping.items(),key=lambda item:len(Path(item[0]).parts),reverse=True):
        original=Path(before)
        if path.is_relative_to(original):return Path(after)/path.relative_to(original)
    return path


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('path');args=parser.parse_args()
    path=resolve(args.path,Path(__file__).resolve().parents[3])
    if not path.exists():parser.error('Resolved path does not exist: '+str(path))
    print(path)


if __name__=='__main__':main()
