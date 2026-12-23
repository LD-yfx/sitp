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


# Matched laser zones on the same geometry. Only the sensor bridge receives the
# zone. The route selector sees an occupancy grid and earlier observations.
for name, blocks in (
    ('longwall', [[-2.8, 2.8, -1.45, .85], [-2.5, -1.9, -3.8, -3.0],
                  [-.7, .1, -3.8, -3.25], [1.6, 2.2, -3.8, -2.9]]),
    ('alcoves', [[-2.6, 2.4, -1.30, .95], [-2.2, -1.6, 2.65, 3.8],
                 [-.1, .45, 3.05, 3.8], [1.4, 1.95, 2.6, 3.8]]),
):
    for side, ymin, ymax in [('north', .98, 3.75), ('south', -3.75, -1.35)]:
        LAYOUTS[f'{name}_{side}'] = dict(
            split='test', bounds=[-7, 7, -4, 4], start=[-5.4, .2, 0.],
            goal=[5.4, .2], interior=blocks, degradation=[-3.45, 3.45, ymin, ymax])


if __name__ == '__main__':
    write_worlds(Path(__file__).resolve().parents[1]/'guidance_worlds', LAYOUTS)
