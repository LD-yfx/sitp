#!/usr/bin/python3
"""Save actual execution readiness; no dependency installation or permission changes."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import socket
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output); output.mkdir(parents=True, exist_ok=True)
    result = dict(sockets=[], packages={}, modules={}, executables={}, ready=True)
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        try:
            with socket.socket(socket.AF_INET, kind) as connection:
                connection.bind(('127.0.0.1', 0))
            row = dict(type=int(kind), ok=True)
        except OSError as exc:
            row = dict(type=int(kind), ok=False, error=str(exc), errno=exc.errno)
            result['ready'] = False
        result['sockets'].append(row)
    for package in ('nav2_amcl', 'nav2_costmap_2d', 'nav2_bringup', 'gazebo_ros', 'cv_bridge'):
        process = subprocess.run(['dpkg-query', '-W', '-f', '${Version}', 'ros-humble-'+package.replace('_', '-')],
                                 capture_output=True, text=True)
        result['packages'][package] = dict(installed=process.returncode == 0, version=process.stdout)
        result['ready'] &= process.returncode == 0
    for name in ('pytest', 'numpy', 'scipy', 'cv2', 'matplotlib', 'rclpy'):
        result['modules'][name] = bool(importlib.util.find_spec(name))
        result['ready'] &= result['modules'][name]
    for name in ('colcon', 'gzserver', 'xacro'):
        result['executables'][name] = shutil.which(name)
        result['ready'] &= result['executables'][name] is not None
    result['disk_free_bytes'] = shutil.disk_usage(output).free
    result['interpretation'] = 'A zero rclpy.init/create_node exit does not verify DDS transport or peer communication.'
    (output/'readiness.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
    return 0 if result['ready'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
