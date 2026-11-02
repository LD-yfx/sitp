"""Sensor source-pair and route-switch evidence; does not control the robot."""
import math


def sensor_effect(pairs, state, end):
    epoch = state.get('epoch')
    if not isinstance(epoch, (int, float)) or end is None:
        return dict(verified=False, status='missing_epoch_or_interval')
    windows = dict(before=(epoch, epoch+8), during=(epoch+8, epoch+28), after=(epoch+28, end))
    groups = []
    for kind in ('scan', 'image'):
        for phase, (a, b) in windows.items():
            selected = [p for p in pairs if p.get('kind') == kind and a <= p.get('t', -1) < b
                        and p.get('raw_sha256') and p.get('output_sha256')]
            changed = sum(p['raw_sha256'] != p['output_sha256'] for p in selected)
            groups.append(dict(kind=kind, phase=phase, paired_frames=len(selected), changed_frames=changed,
                               changed_fraction=changed/len(selected) if selected else None))
    verified = all(g['paired_frames'] >= 3 and
                   (g['changed_fraction'] >= .8 if g['phase'] == 'during' else g['changed_frames'] == 0)
                   for g in groups)
    return dict(verified=verified, status='verified' if verified else 'effect_or_coverage_not_established',
                groups=groups, pairing='identical raw/output source timestamps; payload SHA-256',
                meaning='actual Gazebo measurements changed and returned to passthrough; no claim about AMCL error')


def route_evidence(plans, state):
    """Only the frozen ring's top/bottom homotopy changes count as route switches."""
    rows, previous, switches = [], None, []
    for plan in plans:
        crossings = []
        points = plan.get('points', [])
        for a, b in zip(points, points[1:]):
            if (len(a) != 2 or len(b) != 2 or not all(math.isfinite(v) for v in a+b)
                    or a[0] == b[0] or a[0]*b[0] > 0):
                continue
            alpha = -a[0]/(b[0]-a[0]); y = a[1]+alpha*(b[1]-a[1])
            crossings.append('top' if y > 2 else 'bottom' if y < -2 else 'blocked_center')
        route = tuple(dict.fromkeys(crossings))
        t = max(plan.get('t', 0), plan.get('received_ros', 0))
        if route:
            rows.append(dict(t=t, route=list(route)))
            if previous is not None and route != previous:
                switches.append(dict(t=t, before=list(previous), after=list(route)))
            previous = route
    activation = state.get('scheduled_activation_ros')
    release = state.get('scheduled_release_ros')
    active = [s for s in switches if activation is not None and release is not None
              and activation <= s['t'] <= release]
    return dict(plan_publications=len(plans), topology_observations=rows, route_switches=switches,
                switches_during_event=active,
                observed_detour=any('bottom' in s['before'] and 'top' in s['after'] for s in active),
                scope='test_ring x=0 crossing topology; repeated plans alone do not count as replanning')
