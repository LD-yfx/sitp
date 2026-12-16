"""Benchmark-only probes. Truth is used after navigation to identify the crossing."""
import math

import numpy as np

from quality_aware_navigation.forecast import MAP, DIRECT, NEIGHBOUR, LIVE, branch_indices
from quality_aware_navigation.grid import GridSpec


# Ordered south/north probes on alternate passages. No injected quality values.
PROBES = {
    'dev_asymmetric': (1., -2.5, 2.5),
    # Keep the decision strip inside the width of the dividing wall.
    'dev_rooms': (.2, -4.25, 4.25),
    'test_ring': (2., -3.5, 3.5),
    'test_corridors': (4., -1.5, 1.5),
}


def branches(map_id):
    half, south, north = PROBES[map_id]
    return [[[-half, y], [half, y]] for y in (south, north)]


def sample(msg, lines):
    m = msg.metadata
    spec = GridSpec(m.size_x, m.size_y, m.resolution, m.origin.position.x, m.origin.position.y)
    if msg.header.frame_id != 'map' or abs(m.origin.orientation.z) > 1e-6:
        raise ValueError('benchmark probes require axis-aligned map frame')
    if isinstance(lines, dict):
        return [np.asarray(msg.data).reshape(spec.shape)[tuple(np.array(
            [spec.world_cell(*p) for p in line]).T[::-1])] for line in lines['paths']]
    return np.asarray(msg.data)[branch_indices(spec, lines)]


def summarize(messages, lines):
    req, sources, applied = (sample(messages[k], lines) for k in ('requested', 'sources', 'applied'))
    result = {}
    names = range(len(req)) if isinstance(lines, dict) else ('south', 'north')
    for i, name in enumerate(names):
        result[name] = dict(quality_mean=float(req[i].mean()), master_mean=float(applied[i].mean()),
                            saturated=float((applied[i] == 252).mean()),
                            blocked=float((applied[i] > 252).mean()),
                            **{key: float(((sources[i] & bit) != 0).mean()) for key, bit in
                               [('predicted', MAP), ('direct', DIRECT), ('expanded', NEIGHBOUR),
                                ('live', LIVE)]})
    return result


def crossing(points):
    for a, b in zip(points, points[1:]):
        if a[0] != b[0] and min(a[0], b[0]) <= 0 <= max(a[0], b[0]):
            f = -a[0]/(b[0]-a[0])
            y = a[1]+f*(b[1]-a[1])
            return dict(branch='north' if y > 0 else 'south', y=y,
                        t=a[2]+f*(b[2]-a[2]) if len(a) > 2 else None)
    return None


def initial_support(plan, msg):
    """Intersect the first path with the pre-goal source mask, not later evidence."""
    from .quality_coverage import _plan_coverage
    m = msg.metadata
    geometry = (m.size_x, m.size_y, m.resolution, m.origin.position.x, m.origin.position.y, 0.)
    result = {}
    for name, bit in [('predicted', MAP), ('direct', DIRECT), ('expanded', NEIGHBOUR), ('live', LIVE)]:
        mask = dict(geometry=geometry, cells=dict.fromkeys(np.flatnonzero(np.asarray(msg.data) & bit), True))
        row = _plan_coverage([plan], 0., math.inf, [mask], [0.])['rows'][0]
        result[name] = row['known_length_fraction']
    return result


def route_results(legs, plans, truth, errors, map_id, source_maps=()):
    rows = []
    for leg in legs:
        start, end = leg['mission_start'], leg['mission_end']
        actual = crossing([(p['x'], p['y'], p['t']) for p in truth if start <= p['t'] <= end])
        eligible = [p for p in plans if start <= p['t'] <= end and p['frame'] == 'map'
                    and len(p['points']) > 1]
        first = crossing(eligible[0]['points']) if eligible else None
        row = dict(first_plan=first, actual=actual, branch_rmse_m=None)
        if eligible and len(rows) < len(source_maps):
            row['pre_goal_support'] = initial_support(eligible[0], source_maps[len(rows)])
        if actual:
            # Measure only while crossing the central passage.
            track = [(p['t'], p['x']) for p in truth if start <= p['t'] <= end]
            times, xs = zip(*track)
            selected = [p for p in errors if start <= p['t'] <= end]
            positions = np.interp([p['t'] for p in selected], times, xs)
            square = [p['error_position_m']**2 for p, x in zip(selected, positions)
                      if abs(x) <= PROBES[map_id][0]]
            if square:
                row['branch_rmse_m'] = math.sqrt(sum(square)/len(square))
        rows.append(row)
    return rows


def automatic_lines(world, meta):
    """Independent reconstruction for planned and executed route attribution."""
    import cv2
    from quality_aware_navigation.forecast import predict
    from quality_aware_navigation.topology import extract
    occ = GridSpec(meta['width'], meta['height'], meta['resolution'], *meta['origin'])
    spec = GridSpec(meta['quality_width'], meta['quality_height'], meta['quality_resolution'], *meta['origin'])
    pixels = cv2.imread(str(world/'map.pgm'), cv2.IMREAD_GRAYSCALE)
    prediction = predict(spec, occ, np.where(pixels[::-1] == 254, 0, 100))
    endpoints = [meta['start'][:2], meta['goal']]
    net = extract(prediction.safe, *(spec.world_cell(*p) for p in endpoints))
    return dict(endpoints=endpoints, paths=net.world(spec),
                forks=[spec.cell_center(*p) for p in net.forks], truncated=net.truncated)


def automatic_results(lines, legs, plans, truth, errors, source_maps):
    from scipy.spatial import cKDTree
    trees = [cKDTree(line) for line in lines['paths']]

    def match(points):
        if not trees or len(points) < 2:
            return None
        xy = np.asarray(points)[:, :2]
        # Weight by motion, avoiding stationary samples dominating a match.
        weights = np.linalg.norm(np.diff(xy, axis=0), axis=1)
        if weights.sum() < .5:
            return None
        distance = [float(np.average(tree.query(xy[1:])[0], weights=weights)) for tree in trees]
        order = np.argsort(distance)
        gap = distance[order[1]]-distance[order[0]] if len(trees) > 1 else None
        return dict(route=int(order[0]) if gap is None or gap > .1 else None, gap_m=gap,
                    deviation_m=min(distance))

    rows = []
    for i, leg in enumerate(legs):
        start, end = leg['mission_start'], leg['mission_end']
        eligible = [p for p in plans if start <= p['t'] <= end and p['frame'] == 'map'
                    and len(p['points']) > 1]
        track = [(p['x'], p['y']) for p in truth if start <= p['t'] <= end]
        actual = match(track)
        first = match(eligible[0]['points']) if eligible else None
        row = dict(first_plan=first, actual=actual, plans=len(eligible))
        if eligible and i < len(source_maps):
            row['pre_goal_support'] = initial_support(eligible[0], source_maps[i])
        rows.append(row)
    return rows
