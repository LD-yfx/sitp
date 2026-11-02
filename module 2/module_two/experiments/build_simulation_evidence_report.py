#!/usr/bin/python3
"""Combine immutable analyses; complete-run statistics, no model selection."""
import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import mean, median
import numpy as np


def table(path, rows):
    keys=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('x',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=keys);writer.writeheader();writer.writerows(rows)


def read(path):return list(csv.DictReader(path.open()))
def jsonl(path):return [json.loads(s) for s in path.read_text().splitlines() if s.strip()] if path.exists() else []
def numeric(rows,key):return [float(r[key]) for r in rows if r.get(key) not in ('',None) and math.isfinite(float(r[key]))]


def development_route(plans,truth,state):
    """Registered dev_asymmetric geometry: main building y=-1.2..1.5 at x=0."""
    activation,release=state.get('scheduled_activation_ros'),state.get('scheduled_release_ros')
    if activation is None or release is None:return dict(detour_established=False,status='event_epoch_unavailable')
    def crossings(points):
        out=[]
        for a,b in zip(points,points[1:]):
            if a[0]*b[0]>0 or a[0]==b[0]:continue
            f=-a[0]/(b[0]-a[0]);y=a[1]+f*(b[1]-a[1])
            out.append((f,y,'bottom' if y< -1.2 else 'top' if y>1.5 else 'building'))
        return out
    plan_rows=[]
    for plan in plans:
        for _,y,route in crossings(plan['points']):
            plan_rows.append(dict(t=max(plan.get('t',0),plan.get('received_ros',0)),y=y,route=route))
    physical=[]
    for a,b in zip(truth,truth[1:]):
        for f,y,route in crossings([(a['x'],a['y']),(b['x'],b['y'])]):
            t=a['t']+f*(b['t']-a['t'])
            physical.append(dict(t=t,y=y,route=route,during_event=activation<=t<=release))
    bottom_before=any(p['t']<activation and p['route']=='bottom' for p in plan_rows)
    top_during=any(activation<=p['t']<=release and p['route']=='top' for p in plan_rows)
    top_followed=any(p['t']>=activation and p['route']=='top' for p in physical)
    return dict(geometry='dev_asymmetric central building x=0, y=[-1.2,1.5]',
        initial_bottom_plan=bottom_before,top_plan_during_obstacle=top_during,
        top_route_physically_followed=top_followed,
        detour_established=state.get('scenario')=='partial_block' and bottom_before and top_during and top_followed,
        physical_crossings=physical,plan_crossings=plan_rows,
        interpretation='supplementary development mechanism evidence; not a treatment benefit estimate')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('static-analysis','static-first','dynamic-analysis','dynamic-first','probes','output'):
        parser.add_argument('--'+name,required=True)
    args=parser.parse_args();out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    static=read(Path(args.static_analysis)/'runs.csv');dynamic=read(Path(args.dynamic_analysis)/'runs.csv')
    all_rows=static+dynamic
    first={r['run_id']:r for directory in (args.static_first,args.dynamic_first) for r in read(Path(directory)/'runs.csv')}
    matrix=[]
    for row in all_rows:
        a=first[row['run_id']]
        matrix.append(dict(row,first_attempt_valid=a['valid_evidence'],first_attempt_success=a['success'],
            first_attempt_path=a['evidence_path'],startup_retry_applied=row['actual_attempt_run_id']!=row['run_id']))
    table(out/'matrix_completion.csv',matrix)
    method_rows=[]
    for method in ('geometric','linear','nonlinear','full','no_variance','no_count','no_age','full_rule'):
        rows=[r for r in static if r['phase']=='test' and r['method']==method]
        result=dict(method=method,n=len(rows),valid=sum(r['valid_evidence']=='True' for r in rows),
                    success=sum(r['success']=='True' for r in rows),collisions=sum(numeric(rows,'collision_count')))
        for field in ('position_rmse_m','position_p95_m','yaw_rmse_deg','path_length_m','mission_seconds',
                      'stopped_seconds','quality_known_grid_median','quality_unknown_grid_median',
                      'quality_known_path_median','quality_known_robot_fraction','fallback_fraction',
                      'pose_exceedance_fraction'):
            values=numeric(rows,field);result['mean_'+field]=mean(values) if values else None
        method_rows.append(result)
    table(out/'static_methods.csv',method_rows)
    base={(r['map_id'],r['seed'],r['condition']):r for r in static if r['phase']=='test' and r['method']=='geometric'}
    paired=[];rng=np.random.default_rng(20261101)
    for method in [r['method'] for r in method_rows if r['method']!='geometric']:
        for field in ('position_rmse_m','position_p95_m','path_length_m','mission_seconds'):
            pairs=[]
            for row in static:
                if row['phase']!='test' or row['method']!=method:continue
                b=base[(row['map_id'],row['seed'],row['condition'])]
                if row['valid_evidence']!='True' or b['valid_evidence']!='True':continue
                if row.get(field) and b.get(field):pairs.append(float(row[field])-float(b[field]))
            values=np.asarray(pairs);boot=np.mean(rng.choice(values,(10000,len(values)),replace=True),axis=1)
            paired.append(dict(method=method,metric=field,n_pairs=len(values),mean_method_minus_geometric=float(values.mean()),
                exploratory_bootstrap_95_low=float(np.quantile(boot,.025)),exploratory_bootstrap_95_high=float(np.quantile(boot,.975))))
    table(out/'paired_run_differences.csv',paired)
    correlations=read(Path(args.static_analysis)/'quality_run_correlations.csv');groups=defaultdict(list)
    for row in correlations:
        if row['spearman_rho']:groups[tuple(row[k] for k in ('phase','map_id','condition','method','field','horizon'))].append(float(row['spearman_rho']))
    quality=[]
    for key,values in sorted(groups.items()):
        quality.append(dict(zip(('phase','map_id','condition','method','field','horizon'),key),n_runs=len(values),
            median_run_rho=median(values),negative_runs=sum(v<0 for v in values),minimum_rho=min(values),maximum_rho=max(values)))
    table(out/'quality_by_map_condition.csv',quality)
    exposures=[]
    for map_id in sorted({r['map_id'] for r in static if r['phase']=='test'}):
        for condition in ('normal','visual','laser','combined'):
            rows=[r for r in static if r['phase']=='test' and r['map_id']==map_id and r['condition']==condition]
            exposures.append(dict(map_id=map_id,condition=condition,n_runs=len(rows),
                runs_with_faulted_scan=sum(float(r.get('faulted_scans') or 0)>0 for r in rows),
                runs_with_faulted_image=sum(float(r.get('faulted_images') or 0)>0 for r in rows),
                total_faulted_scans=sum(numeric(rows,'faulted_scans')),total_faulted_images=sum(numeric(rows,'faulted_images'))))
    table(out/'actual_degradation_exposure.csv',exposures)
    probes=[]
    for record in json.loads((Path(args.probes)/'index.json').read_text())['runs']:
        trial=Path(record['result_path']).parent;result=json.loads((trial/'result.json').read_text())
        event_rows=jsonl(trial/'dynamic_events.jsonl');state=event_rows[-1] if event_rows else {};summary=result['dynamic_summary']
        route=development_route(jsonl(trial/'plans.jsonl'),jsonl(trial/'truth.jsonl'),state)
        (out/(record['run_id']+'_route.json')).write_text(json.dumps(route,indent=2)+'\n')
        probes.append(dict(run_id=record['run_id'],scenario=result['scenario'],method=result['method'],
            valid=result['valid_evidence'],success=result['success'],collision_count=result['collision_count'],
            event_timing_valid=summary.get('event_timing_valid',False),sequence_completed=summary.get('sequence_completed',False),
            detour_established=route['detour_established'],
            sustained_stop=summary.get('possible_closure_motion',{}).get('first_sustained_stop'),
            stop_confirmed_delay_sec=summary.get('possible_closure_motion',{}).get('stop_confirmed_delay_sec'),
            stopped_one_second_before_release=summary.get('recovery',{}).get('stopped_for_one_second_before_release'),
            recovery_motion_onset_delay_sec=summary.get('recovery',{}).get('motion_onset_delay_sec'),evidence_path=str(trial)))
    table(out/'development_mechanism_probes.csv',probes)
    counts=dict(planned=len(matrix),executed=sum(r['executed']=='True' for r in matrix),
        valid=sum(r['valid_evidence']=='True' for r in matrix),success=sum(r['success']=='True' for r in matrix),
        first_attempt_valid=sum(r['first_attempt_valid']=='True' for r in matrix),
        first_attempt_success=sum(r['first_attempt_success']=='True' for r in matrix),
        unchanged_condition_startup_retries=sum(r['startup_retry_applied'] for r in matrix),
        additional_development_probes=len(probes),statistical_unit='complete_run',real_robot_validation=False,
        positive_navigation_benefit_established=False,quality_generalization_established=False)
    (out/'completion.json').write_text(json.dumps(counts,indent=2)+'\n')
    plots(out,method_rows,correlations,probes)
    print(json.dumps(counts))


def plots(out,methods,correlations,probes):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    names=[r['method'] for r in methods];fig,axes=plt.subplots(1,2,figsize=(12,4),layout='constrained')
    axes[0].bar(names,[r['mean_position_rmse_m'] for r in methods],color='steelblue')
    axes[0].set_ylabel('Mean complete-run AMCL position RMSE (m)')
    axes[1].bar(names,[r['success']/r['n'] for r in methods],color='seagreen');axes[1].set(ylim=(0,1.05),ylabel='Navigation successes / 24 runs')
    for ax in axes:ax.tick_params(axis='x',rotation=50);ax.grid(axis='y',alpha=.2)
    fig.suptitle('Frozen static simulation test: no demonstrated positioning benefit')
    fig.savefig(out/'static_comparison.png',dpi=180);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
    for ax,map_id in zip(axes,('test_ring','test_corridors')):
        for index,field in enumerate(('q_visual','q_laser','q_fused')):
            values=[float(r['spearman_rho']) for r in correlations if r['phase']=='test' and r['map_id']==map_id and r['method']=='geometric' and r['field']==field and r['horizon']=='current' and r['spearman_rho']]
            ax.scatter(np.full(len(values),index),values,s=22,alpha=.7)
            if values:ax.plot([index-.2,index+.2],[median(values)]*2,'k-')
        ax.axhline(0,color='gray',lw=.8);ax.set(xticks=range(3),xticklabels=['Q_v','Q_l','Q_fused'],ylim=(-1,1),title=map_id,ylabel='Complete-run Spearman rho')
    fig.suptitle('Frozen MLP: map-dependent quality/error relationship; 12 runs/map')
    fig.savefig(out/'quality_generalization.png',dpi=180);plt.close(fig)
    chosen=[p for p in probes if p['scenario']=='full_block' and p['method']=='full']
    if chosen:
        trial=Path(chosen[0]['evidence_path']);truth=jsonl(trial/'truth.jsonl');state=jsonl(trial/'dynamic_events.jsonl')[-1]
        t=[];speed=[]
        for a,b in zip(truth,truth[1:]):
            dt=b['t']-a['t']
            if 0<dt<=.1:t.append(a['t']-state['epoch']);speed.append(math.hypot(b['x']-a['x'],b['y']-a['y'])/dt)
        fig,ax=plt.subplots(figsize=(10,3.5),layout='constrained');ax.plot(t,speed,lw=.8,label='Measured truth displacement / source dt (evaluation only)')
        ax.axvspan(8,70,alpha=.15,color='red',label='Physical barrier active (service brackets)')
        ax.set(xlabel='Source seconds since fixed event epoch',ylabel='Physical linear speed (m/s)',title='Supplementary development full-block mechanism; frozen full model')
        ax.legend(fontsize=8);fig.savefig(out/'development_full_block_motion.png',dpi=180);plt.close(fig)


if __name__=='__main__':main()
