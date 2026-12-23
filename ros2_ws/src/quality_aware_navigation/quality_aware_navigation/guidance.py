"""Goal-directed automatic guidance. Nav2 always owns collision avoidance."""
import json
import math
import numpy as np
from scipy.ndimage import distance_transform_edt

from .adaptive import fuse, Sensors
from .forecast import MAP
from .survey import segments
from .topology import extract
from .uncertainty import rollout


class Selector:
    def __init__(self):
        self.index = None
        self.since = -math.inf
        self.pending = None
        self.votes = 0

    def choose(self, scores, now):
        new = int(np.argmin(scores)) if scores and np.isfinite(scores).any() else None
        old = self.index
        reason = 'initial'
        if old is not None and math.isfinite(scores[old]):
            if new == old or scores[new] >= .95*scores[old] or now-self.since < 2.:
                self.pending = None
                return old, 'hold'
            self.votes = self.votes+1 if self.pending == new else 1
            self.pending = new
            if self.votes < 3:
                return old, 'confirming'
            reason = 'risk_change'
        elif old is not None:
            reason = 'obstacle'
        self.index, self.since, self.pending = new, now, None
        return new, reason if new is not None else 'blocked'


def first_preference(reports, truncated=False):
    """Abstain on weak history, narrow score gaps or an excessive initial detour.

    Length compares the extracted skeletons, not a claim about Nav2 travel
    distance. A blocked alternative never competes with a feasible one.
    """
    available = sorted((r for r in reports if not r['blocked']), key=lambda r: r['score'])
    if len(available) < 2:
        return None
    if truncated:
        return 'incomplete_network'
    if min(r['exclusive_support'] for r in available) < .5:
        return 'weak_history'
    if available[0]['score'] >= .95*available[1]['score']:
        return 'close_scores'
    if available[0]['length_m'] > 1.1*min(r['length_m'] for r in available):
        return 'detour_limit'
    return None


class Guidance:
    def __init__(self, prediction, endpoints, mode, history=None, model=None, k=4):
        self.prediction, self.mode, self.model = prediction, mode, model
        spec = prediction.spec
        self.network = extract(prediction.safe, *(spec.world_cell(*p) for p in endpoints), k=k)
        self.selector = Selector()
        self.parts = []
        self.initial_abstention = None
        self.exclusive = []
        for path in self.network.routes:
            x, y = np.array(path).T
            arc = np.r_[0., np.cumsum(np.hypot(np.diff(x), np.diff(y)))]*spec.resolution
            h = segments(path, spec.resolution, *history) if history is not None else None
            mask = np.ones(spec.shape, bool)
            mask[y, x] = False
            offset = distance_transform_edt(mask)*spec.resolution
            self.parts.append((x, y, arc, h, set(), offset))

        for j, (x, y, *_) in enumerate(self.parts):
            separate = np.ones(len(x), dtype=bool)
            for other, part in enumerate(self.parts):
                if other != j:
                    separate &= part[-1][y, x] > .25
            self.exclusive.append(separate)

    def update(self, grid, now, sensors, position, blocked=None, gain=10.):
        p, spec = self.prediction, self.prediction.spec
        costs = np.zeros(spec.shape, np.uint8)
        sources = np.zeros_like(costs)
        sources[p.safe] = MAP
        if self.mode == 'auto_map':
            sensors = Sensors()
        forecast = [] if self.mode == 'auto_nohead' else sensors.estimate(self.model)
        scores, reports, committed = [], [], False
        for path, (x, y, arc, h, quarantine, _) in zip(self.network.routes, self.parts):
            i = 0
            connector = 0.
            if position is not None:
                ds = np.hypot(x-position[0], y-position[1])*spec.resolution
                i = int(ds.argmin())
                connector = float(ds[i])
            if position is not None and self.selector.index == len(reports):
                # Once past the final divergence, keep this corridor until an
                # obstacle invalidates it. Near-goal projections can otherwise
                # appear cheaper on a route whose fork is already behind us.
                committed = not any(fork in path[i:] for fork in self.network.forks)
            distance = abs(arc-arc[i])+connector
            if self.mode == 'auto_map':
                risk = p.risk[y, x]
            else:
                risk, marks = fuse(p, path, h, quarantine, grid, now, sensors, distance, forecast)
                sources[y, x] |= marks
            report = rollout(path[i:], risk[i:], spec.resolution,
                             sensors.sigma if sensors.sigma is not None else .1, forecast)
            report.pop('profile_m')
            report['score'] += 2*connector
            report['blocked'] = bool(blocked is not None and blocked[y[i:], x[i:]].any())
            report['history_conflicts'] = len(quarantine)
            report['exclusive_support'] = 0.
            report['connector_m'] = connector
            report['risk_score'] = report['score'] - report['length_m'] - 2*connector
            if h is not None:
                supported = (h['reliability'] > 0) & ~np.isin(h['bins'], list(quarantine))
                report['history_coverage'] = float(supported.mean())
                region = self.exclusive[len(reports)]
                if region.any():
                    report['exclusive_support'] = float(supported[region].mean())
                report['max_loo_shift'] = float(h['loo_shift'].max())
            scores.append(math.inf if report['blocked'] else report['score'])
            reports.append(report)
        # Latch abstention for this leg. Re-evaluating after the fork would
        # turn a geometric choice into a spurious late recommendation.
        if (self.mode == 'auto_guarded' and self.selector.index is None and
                self.initial_abstention is None and position is not None):
            self.initial_abstention = first_preference(reports, self.network.truncated)
        if self.mode == 'auto_guarded' and position is None:
            best, reason = None, 'waiting_pose'
        elif self.initial_abstention and all(np.isfinite(scores)):
            best, reason = None, self.initial_abstention
        elif committed and math.isfinite(scores[self.selector.index]):
            best, reason = self.selector.index, 'committed'
        else:
            best, reason = self.selector.choose(scores, now)
        info = dict(forward_mode=self.mode, decision=reason, selected=best,
                    candidate_count=len(scores), forks=len(self.network.forks),
                    truncated=self.network.truncated, candidates=json.dumps(reports, allow_nan=False),
                    future_max_m=json.dumps(forecast), sigma_xy=sensors.sigma)
        if best is None or len(scores) == 1:
            return costs, sources, info
        # Penalise only the rival's exclusive corridor. Leave shared trunks untouched.
        preferred = self.parts[best][-1]
        for j, score in enumerate(scores):
            if best == j:
                continue
            delta = (score-scores[best])/max(scores[best], .01)
            if reason == 'confirming':
                delta = max(.04, delta)
            if delta <= .01:
                continue
            other = self.parts[j][-1]
            zone = p.safe & (other < preferred-.25) & (other <= 1.6)
            if gain > 0:
                costs[zone] = np.maximum(costs[zone], round(130*min(1., gain*delta)))
        return costs, sources, info


def obstacle_mask(spec, master, data):
    """Project inscribed/lethal/unknown master cells only. Soft costs never feed back."""
    if master.frame != spec.frame or len(data) != master.width*master.height:
        raise ValueError('incompatible master costmap')
    lethal = np.asarray(data).reshape(master.shape) >= 253
    if spec.yaw != 0 or master.yaw != 0:
        raise ValueError('master projection requires axis-aligned grids')
    y, x = np.indices(spec.shape)
    i = np.floor((spec.origin_x-master.origin_x+(x+.5)*spec.resolution)/master.resolution+1e-6).astype(int)
    j = np.floor((spec.origin_y-master.origin_y+(y+.5)*spec.resolution)/master.resolution+1e-6).astype(int)
    valid = (i >= 0) & (j >= 0) & (i < master.width) & (j < master.height)
    mask = ~valid
    mask[valid] = lethal[j[valid], i[valid]]
    return mask
