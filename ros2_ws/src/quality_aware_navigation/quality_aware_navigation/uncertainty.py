"""Scalar variance rollout for route ranking and an empirically fitted error head."""
import math
import numpy as np


def rollout(points, risk, resolution, sigma, forecast=()):
    """Assumed process variance per metre and exponential information recovery.

    This is a planning proxy, independent of the AMCL state estimator.
    """
    if (len(points) != len(risk) or not len(points) or not np.isfinite(risk).all()
            or min(risk) < 0 or max(risk) > 1 or not math.isfinite(sigma) or sigma < 0
            or not math.isfinite(resolution) or resolution <= 0):
        raise ValueError('invalid risk profile')
    initial = max([sigma, *forecast])
    variance = peak = initial**2
    distance = integral = stretch = longest = recovery = after_peak = 0.
    recovered = False
    trajectory = [initial]
    for a, b, value in zip(points, points[1:], risk[1:]):
        ds = math.dist(a, b)*resolution
        distance += ds
        stretch = stretch+ds if value >= .55 else 0.
        longest = max(longest, stretch)
        predicted = variance + ds*(.0004+.013*value**2)*(1+min(stretch, 4.)/4)
        variance = .025**2+(predicted-.025**2)*math.exp(-1.6*(1-value)**2*ds)
        std = math.sqrt(variance)
        trajectory.append(std)
        integral += ds*std
        if variance >= peak:
            peak, after_peak, recovery, recovered = variance, 0., 0., False
        elif not recovered:
            after_peak += ds
            recovery = after_peak
            recovered = std <= max(.06, .7*math.sqrt(peak))
    return dict(length_m=distance, weak_m=longest, peak_m=math.sqrt(peak),
                mean_m=integral/max(distance, 1e-8), end_m=trajectory[-1],
                recovery_m=recovery if recovered else None, profile_m=trajectory,
                score=distance+4*integral+6*math.sqrt(peak)+.25*longest+3*trajectory[-1])


def features(sigma, yaw_sigma, speed, turn, laser, visual):
    x = np.array([sigma, yaw_sigma, abs(speed), abs(turn), 1-laser, 1-visual])
    if not np.isfinite(x).all() or min(x) < 0 or max(x[-2:]) > 1:
        raise ValueError('invalid forecast features')
    return x


def horizons(model, x):
    z = np.clip((x-np.asarray(model['mean']))/model['scale'], -4, 4)
    y = np.r_[1., z] @ np.asarray(model['weights'])
    if y.shape != (3,) or not np.isfinite(y).all():
        raise ValueError('invalid horizon model')
    return np.maximum.accumulate(y.clip(0., 1.)).tolist()
