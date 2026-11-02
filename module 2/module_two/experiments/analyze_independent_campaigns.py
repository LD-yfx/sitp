#!/usr/bin/python3
"""Analyze sealed independent runs. All resampling/aggregation units are runs.

This program is offline: no parameter selection, score feedback or ROS commands.
It retains failures and separate successful-only metrics, and reads no proxy data.
"""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

import numpy as np

from quality_localization_benchmark.campaign import collect_results
from quality_localization_benchmark.dynamic_evaluation import _truth, _motion
from quality_localization_benchmark.summarize import summarize_records, write_summary
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'integration'))
from retry_startup_failures import eligible_startup_retry
from recorded_interval import episode_interval

QUALITY_FIELDS = ('q_visual', 'q_laser', 'q_fused')
METRICS = ('position_rmse_m', 'position_p95_m', 'yaw_rmse_deg', 'path_length_m', 'mission_seconds',
           'stopped_seconds', 'stop_episodes', 'collision_count', 'pose_exceedance_fraction',
           'quality_known_grid_median', 'quality_known_path_median', 'quality_known_robot_fraction',
           'fallback_fraction', 'faulted_scan_fraction', 'faulted_image_fraction')


def jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()] if Path(path).exists() else []


def number(value):
    try:
        return float(value) if value is not None and math.isfinite(float(value)) else None
    except (TypeError, ValueError):
        return None


def get(value, *keys):
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def table(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader(); writer.writerows(rows)


def analyze(campaigns, output, retries=()):
    output = Path(output); output.mkdir(parents=True, exist_ok=False)
    runs, correlations, bins, dynamic, data_sources, relation_groups = [], [], [], [], [], defaultdict(list)
    replacements = {}
    for retry_root in retries:
        listing = json.loads((Path(retry_root)/'retries.json').read_text())
        for retry in listing['runs']:
            path = Path(retry['result_path'])
            if not path.exists():continue
            if hashlib.sha256(path.read_bytes()).hexdigest() != retry['result_sha256']:
                raise ValueError('retry result seal mismatch')
            result = json.loads(path.read_text())
            if result.get('valid_evidence') is True:
                result['quality_pairs'] = jsonl(path.parent/'quality_pairs.jsonl')
                result['actual_attempt_run_id'] = result['run_id']
                replacements[retry['original_run_id']] = (result, path.parent)
    for campaign in campaigns:
        root = Path(campaign).resolve()
        plan, records, partial = collect_results(root)
        for run in plan['runs']:
            if run['run_id'] in replacements:
                log = root/'runs'/run['run_id']/'artifacts/launch.log'
                if not eligible_startup_retry(records[run['run_id']], log.read_text() if log.exists() else ''):
                    raise ValueError('Only recorded pre-goal infrastructure failures can be replaced')
                result, _ = replacements[run['run_id']]
                records[run['run_id']] = dict(result, run_id=run['run_id'])
        write_summary(summarize_records(plan, records), output/root.name, plots=True)
        for run in plan['runs']:
            identity = {k: run.get(k, '') for k in ('run_id', 'phase', 'map_id', 'seed', 'condition', 'method', 'scenario')}
            row = dict(identity, executed=run['run_id'] in records, evidence_path='', success=None, valid_evidence=None)
            result = records.get(run['run_id'])
            if result is None:
                runs.append(row); continue
            job = root/'runs'/run['run_id']; artifacts = job/'artifacts'
            if run['run_id'] in replacements:artifacts = replacements[run['run_id']][1]
            row.update(evidence_path=str(artifacts), success=result.get('success'), valid_evidence=result.get('valid_evidence'),
                       actual_attempt_run_id=result.get('actual_attempt_run_id', run['run_id']),
                       pose_metrics_valid=result.get('pose_metrics_valid'),
                       failure_reason=';'.join((result.get('failure_reasons') or [])+(result.get('invalid_reasons') or [])),
                       position_rmse_m=get(result, 'position_error', 'rmse_m'),
                       position_p95_m=get(result, 'position_error', 'p95_m'),
                       yaw_rmse_deg=get(result, 'yaw_error', 'rmse_deg'),
                       yaw_p95_deg=get(result, 'yaw_error', 'p95_deg'),
                       path_length_m=result.get('truth_path_length_m'), mission_seconds=result.get('mission_seconds'),
                       wall_seconds=result.get('wall_seconds'), collision_count=result.get('collision_count'),
                       estimate_coverage=result.get('estimate_coverage'), estimate_dropout_count=result.get('estimate_dropout_count'),
                       pose_exceedance_fraction=result.get('pose_exceedance_fraction_observed_time'),
                       quality_known_grid_median=get(result, 'quality_coverage', 'known_fraction', 'median'),
                       quality_unknown_grid_median=1-get(result, 'quality_coverage', 'known_fraction', 'median')
                           if get(result, 'quality_coverage', 'known_fraction', 'median') is not None else None,
                       quality_known_path_median=get(result, 'quality_coverage', 'plans', 'known_length_fraction', 'median'),
                       quality_known_robot_fraction=get(result, 'quality_coverage', 'estimated_trajectory', 'known_fraction_of_mission_time'),
                       fallback_fraction=get(result, 'cost_consumption', 'fallback_fraction'),
                       fusion=result.get('fusion'), strategies=json.dumps(result.get('actual_fusion_strategy_counts'), sort_keys=True))
            faults = result.get('sensor_fault_counter_delta') or {}
            row.update(scan_frames=faults.get('scans'), image_frames=faults.get('images'),
                       faulted_scans=faults.get('faulted_scans'), faulted_images=faults.get('faulted_images'),
                       faulted_scan_fraction=faults.get('faulted_scans',0)/faults['scans'] if faults.get('scans') else None,
                       faulted_image_fraction=faults.get('faulted_images',0)/faults['images'] if faults.get('images') else None)
            legs = result.get('leg_actions') or []
            if legs and result.get('mission_seconds') is not None:
                start,end,_ = episode_interval(result,artifacts)
                _, segments, _ = _truth(jsonl(artifacts/'truth.jsonl'), start, end)
                motion = _motion(segments, [start, end])
                row['stopped_seconds'] = motion.get('stopped_seconds')
                row['motion_coverage'] = motion.get('coverage')
                row['stop_episodes'] = sum(b-a >= 1-1.e-9 for a, b in motion.get('stopped_intervals', []))
            pairs = result.get('quality_pairs', [])
            if result.get('valid_evidence'):
                for field in QUALITY_FIELDS:
                    finite = [p[field] for p in pairs if number(p.get(field)) is not None]
                    row['mean_'+field] = mean(finite) if finite else None
                relation_groups[(run['map_id'], run['condition'], run['method'])].extend(pairs)
                for field in QUALITY_FIELDS:
                    for horizon, error_field, yaw_field in (
                            ('current', 'error_position_m', 'error_yaw_rad'),
                            ('future_1s', 'future_1s_max_error_m', 'future_1s_max_yaw_error_rad')):
                        selected = [p for p in pairs if all(number(p.get(k)) is not None for k in (field, error_field, yaw_field))]
                        q = [p[field] for p in selected]; e = [p[error_field] for p in selected]
                        from scipy.stats import spearmanr
                        rho = float(spearmanr(q, e).correlation) if len(q) > 1 and np.ptp(q) > 0 and np.ptp(e) > 0 else None
                        correlations.append(dict(identity, field=field, horizon=horizon, n_frames=len(selected), spearman_rho=rho))
                        for index in range(10):
                            chosen = [p for p in selected if min(9, int(p[field]*10)) == index]
                            errors = [p[error_field] for p in chosen]
                            bins.append(dict(identity, field=field, horizon=horizon, lower=index/10, upper=(index+1)/10,
                                n_frames=len(chosen), low_frame_count=len(chosen) < 10,
                                error_median_m=float(np.median(errors)) if errors else None,
                                error_p95_m=float(np.quantile(errors, .95)) if errors else None,
                                pose_exceedance_fraction=mean(p[error_field] > .3 or p[yaw_field] > math.radians(10) for p in chosen) if chosen else None))
            event = result.get('dynamic_summary')
            if event:
                dynamic.append(dict(identity, success=result.get('success'), valid_evidence=result.get('valid_evidence'),
                    sequence_completed=event.get('sequence_completed'), event_timing_valid=event.get('event_timing_valid'),
                    contact_count=get(event, 'contacts', 'combined_contact_count'),
                    physical_stop_confirmed_delay_s=get(event, 'confirmed_closure_motion', 'stop_confirmed_delay_sec'),
                    late_closure_moving_fraction=get(event, 'late_closure_motion', 'moving_fraction_of_observed_time'),
                    recovery_motion_confirmed_delay_s=get(event, 'recovery', 'motion_confirmed_delay_sec'),
                    observed_detour=get(event, 'route_evidence', 'observed_detour'),
                    sensor_effect_verified=get(event, 'sensor_source_pairs', 'verified')))
            data_sources.append(dict(identity, evidence_path=str(artifacts),
                bag_files=[dict(path=str(p), bytes=p.stat().st_size) for p in sorted((artifacts/'bag').glob('*')) if p.is_file()],
                manifest_sha256=hashlib.sha256((artifacts/'manifest.json').read_bytes()).hexdigest()
                    if (artifacts/'manifest.json').exists() else None))
            runs.append(row)
    groups = defaultdict(list)
    for row in runs:
        groups[tuple(row.get(k) for k in ('phase', 'map_id', 'condition', 'method', 'scenario'))].append(row)
    group_rows = []
    for key, selected in groups.items():
        report = dict(zip(('phase', 'map_id', 'condition', 'method', 'scenario'), key))
        report.update(planned=len(selected), executed=sum(r['executed'] for r in selected),
                      valid=sum(r.get('valid_evidence') is True for r in selected),
                      successes=sum(r.get('success') is True for r in selected))
        for scope in ('all_valid', 'successful_only'):
            chosen = [r for r in selected if r.get('valid_evidence') is True and (scope == 'all_valid' or r.get('success') is True)]
            for metric in METRICS:
                values = [r[metric] for r in chosen if number(r.get(metric)) is not None]
                report[scope+'_'+metric+'_mean'] = mean(values) if values else None
        group_rows.append(report)
    macro_groups = defaultdict(list)
    for row in bins:
        if row['n_frames']:
            macro_groups[tuple(row[k] for k in ('phase', 'map_id', 'condition', 'method', 'field', 'horizon', 'lower', 'upper'))].append(row)
    macro_bins = []
    for key, selected in macro_groups.items():
        row = dict(zip(('phase', 'map_id', 'condition', 'method', 'field', 'horizon', 'lower', 'upper'), key))
        row.update(n_runs=len(selected), low_run_count=len(selected) < 3,
                   median_of_run_error_medians_m=median(r['error_median_m'] for r in selected),
                   mean_run_exceedance_fraction=mean(r['pose_exceedance_fraction'] for r in selected))
        macro_bins.append(row)
    for name, rows in [('runs.csv', runs), ('groups.csv', group_rows), ('quality_run_correlations.csv', correlations),
                       ('quality_run_bins.csv', bins), ('quality_run_macro_bins.csv', macro_bins), ('dynamic_runs.csv', dynamic)]:
        table(output/name, rows)
    (output/'dataset_manifest.json').write_text(json.dumps(dict(version='independent_gazebo_amcl_v2',
        scope='simulation_only', statistical_unit='complete_run', campaigns=list(map(str, campaigns)),
        infrastructure_retry_roots=list(map(str,retries)), first_attempt_reports_required=bool(retries), runs=data_sources), indent=2)+'\n')
    plots(output, runs, correlations)
    return dict(output=str(output), planned=len(runs), executed=sum(r['executed'] for r in runs),
                valid=sum(r.get('valid_evidence') is True for r in runs), successes=sum(r.get('success') is True for r in runs))


def plots(output, runs, correlations):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    development = [r for r in runs if r['phase'] == 'calibration' and r.get('valid_evidence')]
    if development:
        fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout='constrained')
        for index, condition in enumerate(('normal', 'visual', 'laser', 'combined')):
            chosen = [r for r in development if r['condition'] == condition]
            for r in chosen:
                axes[0].scatter(index, r['position_rmse_m'], s=30, alpha=.7)
                axes[1].scatter(index, r.get('mean_q_visual'), marker='o', color='tab:orange')
                axes[1].scatter(index+.15, r.get('mean_q_laser'), marker='x', color='tab:blue')
        for ax in axes:
            ax.set_xticks(range(4), ('normal', 'visual', 'laser', 'combined')); ax.grid(alpha=.2)
        axes[0].set_ylabel('Independent AMCL position RMSE (m); one dot/run')
        axes[1].set_ylabel('Run mean Q_v (orange) / Q_l (blue)'); axes[1].set_ylim(0, 1)
        fig.suptitle('Fixed-route development data: retain visual degradation without AMCL failure')
        fig.savefig(output/'development_sensor_counterexample.png', dpi=160); plt.close(fig)
    chosen = [r for r in correlations if r['horizon'] == 'current' and r['spearman_rho'] is not None]
    if chosen:
        fig, ax = plt.subplots(figsize=(9, 4), layout='constrained')
        for index, field in enumerate(QUALITY_FIELDS):
            values = [r['spearman_rho'] for r in chosen if r['field'] == field]
            ax.scatter(np.full(len(values), index), values, alpha=.45, s=18)
            if values:ax.plot([index-.2, index+.2], [median(values)]*2, color='black')
        ax.axhline(0, color='gray', linewidth=.8); ax.set_xticks(range(3), QUALITY_FIELDS)
        ax.set(ylim=(-1, 1), ylabel='Within-run Spearman rho with position error',
               title='Each dot is a complete run; black bar = median run rho')
        fig.savefig(output/'quality_run_correlations.png', dpi=160); plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign', action='append', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--retry-root', action='append', default=[])
    args = parser.parse_args()
    print(json.dumps(analyze(args.campaign, args.output, args.retry_root)))
