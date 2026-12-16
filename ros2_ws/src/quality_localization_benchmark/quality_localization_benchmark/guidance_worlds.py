"""Held-out worlds independent of the original v2 map registry."""
from pathlib import Path
from .worlds import write_worlds

LAYOUTS = {
    'fork_equal': dict(split='test', bounds=[-6, 6, -4, 4],
                       start=[-4.8, 0., 0.], goal=[4.8, 0.],
                       interior=[[-2., 2., -1.3, 1.3], [-1.9, -1.3, 3.1, 3.8],
                                 [1.1, 1.8, 3.2, 3.8]],
                       degradation=[-3.5, 3.5, -3.7, -1.35]),
    'fork_detour': dict(split='test', bounds=[-7, 7, -4, 4],
                        start=[-5.4, .1, 0.], goal=[5.4, .1],
                        interior=[[-2.4, 2.5, -1.5, 1.], [-2., -1.4, -3.8, -3.2],
                                  [.1, .8, -3.8, -3.3], [2.2, 2.9, -3.8, -3.1]],
                        degradation=[-3.8, 3.8, 1.05, 3.7]),
}


if __name__ == '__main__':
    write_worlds(Path(__file__).resolve().parents[1]/'guidance_worlds', LAYOUTS)
