"""Directional, confidence-weighted route risk with local conflict quarantine."""
from dataclasses import dataclass
import math

import numpy as np

from .forecast import LIVE, MAP
from .uncertainty import features, horizons

AUTO = ('auto_map', 'auto_live', 'auto')


@dataclass
class Sensors:
    laser: float = None
    visual: float = None
    sigma: float = None
    yaw_sigma: float = None
    speed: float = 0.
    turn: float = 0.
    age: float = 0.

    def estimate(self, model):
        if (model is None or self.age > .5 or
                None in (self.sigma, self.yaw_sigma, self.laser, self.visual)):
            return []
        return horizons(model, features(self.sigma, self.yaw_sigma, self.speed, self.turn,
                                        self.laser, self.visual))


def fuse(prediction, path, history, quarantine, grid, now, sensors, distance, forecast):
    """Only recent sensor evidence influences the next few metres."""
    x, y = np.asarray(path).T
    geo = prediction.risk[y, x]
    source = np.full(len(path), MAP, dtype=np.uint8)
    sigma = sensors.sigma
    dispersion = min(sigma/.25, 1.) if sigma is not None else 0.
    # Prior confidence decreases for weak geometry and poorly constrained pose.
    weight = (1-.5*geo)/(1+dispersion)
    total = weight*geo
    current = grid.known[y, x] & (now-grid.last_observed[y, x] <= 1.)
    observed = 1-grid.mean[y, x]
    if history is not None:
        bins = history['bins']
        conflict = current & (grid.count[y, x] >= 3) & (abs(observed-history['risk']) > .25)
        quarantine.update(bins[conflict].tolist())
        w = np.where(np.isin(bins, list(quarantine)), 0., history['reliability'])
        source[w > 0] |= history['source'][w > 0].astype(np.uint8)
        total += w*history['risk']
        weight += w
    if sensors.age <= .5 and sensors.age >= 0:
        trust = math.exp(-sensors.age/.5)
        # The laser is the primary positioning sensor in this benchmark.
        for q, base, span in ((sensors.laser, 1., 2.), (sensors.visual, .45, 1.)):
            if q is None:
                continue
            w = base*trust*np.exp(-distance/span)*(distance <= 3.)
            source[w > 0] |= LIVE
            total += w*(1-q)
            weight += w
    w = np.where(current, np.minimum(1., grid.count[y, x]/5.)/
                 (1+20*grid.variance[y, x]), 0.)
    source[w > 0] |= LIVE
    total += w*np.where(current, observed, 0.)
    risk = total/(weight+w)
    pressure = dispersion
    if forecast:
        pressure += np.interp(distance/max(abs(sensors.speed), .1), [1., 2., 3.],
                              forecast, right=0.)/.25
    return np.clip(risk+pressure*risk*(1-risk), 0., 1.), source
