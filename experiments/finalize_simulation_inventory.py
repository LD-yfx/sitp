#!/usr/bin/python3
"""Final auditable inventory: keep primary and exposure cohorts distinct."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean
from recorded_interval import episode_interval


def rows(path):return list(csv.DictReader(path.open()))
def table(path,data):
    keys=list(dict.fromkeys(k for r in data for k in r))
    with path.open('x',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=keys);w.writeheader();w.writerows(data)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();r=Path(args.root);out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    primary=[dict(x,cohort='primary_243') for x in rows(r/'validated_primary_report/matrix_completion.csv')]
    first={x['run_id']:x for x in rows(r/'exposure_analysis_first_attempts/runs.csv')}
    exposure=[];payload_audits=[]
    for row in rows(r/'exposure_analysis_resolved/runs.csv'):
        original=first[row['run_id']]
        exposure.append(dict(row,cohort='exposure_supplement_72',first_attempt_valid=original['valid_evidence'],
            first_attempt_success=original['success'],first_attempt_path=original['evidence_path'],
            startup_retry_applied=str(row['actual_attempt_run_id']!=row['run_id'])))
        trial=Path(row['evidence_path']);result=json.loads((trial/'result.json').read_text())
        if row['valid_evidence']!='True':
            payload_audits.append(dict(run_id=row['run_id'],verified=False,status='invalid_run'));continue
        start,end,_=episode_interval(result,trial)
        pairs=[json.loads(x) for x in (trial/'sensor_pairs.jsonl').read_text().splitlines()]
        tests=[]
        for kind in ('scan','image'):
            selected=[p for p in pairs if p.get('kind')==kind and start<=p.get('t',-1)<=end and p.get('raw_sha256') and p.get('output_sha256')]
            changed=sum(p['raw_sha256']!=p['output_sha256'] for p in selected)
            should_change=row['condition']=='combined' or (kind=='scan' and row['condition']=='laser') or (kind=='image' and row['condition']=='visual')
            fraction=changed/len(selected) if selected else None
            tests.append(dict(kind=kind,paired_frames=len(selected),changed_frames=changed,changed_fraction=fraction,
                should_change=should_change,verified=bool(len(selected)>=20 and (fraction>=.8 if should_change else changed==0))))
        payload_audits.append(dict(run_id=row['run_id'],verified=all(t['verified'] for t in tests),tests=tests))
    if len(primary)!=243 or len(exposure)!=72:raise ValueError('Incomplete inventory; preserve partial output and finish collection')
    matrix=primary+exposure;table(out/'experiment_matrix_315.csv',matrix)
    methods=[]
    for method in sorted({x['method'] for x in exposure}):
        chosen=[x for x in exposure if x['method']==method];entry=dict(method=method,n=len(chosen),
            valid=sum(x['valid_evidence']=='True' for x in chosen),success=sum(x['success']=='True' for x in chosen))
        for field in ('position_rmse_m','position_p95_m','path_length_m','mission_seconds','collision_count',
                      'quality_known_grid_median','quality_known_path_median','fallback_fraction'):
            values=[float(x[field]) for x in chosen if x.get(field) not in ('',None)]
            entry['mean_'+field]=mean(values) if values else None
        methods.append(entry)
    table(out/'exposure_methods.csv',methods)
    (out/'exposure_payload_audit.json').write_text(json.dumps(dict(scope='same-source-stamp raw/output payload SHA, mission interval only; global fixed intensity sensor conditions',
        expected_runs=72,verified_runs=sum(t['verified'] for t in payload_audits),runs=payload_audits),indent=2)+'\n')
    cohorts=[]
    for name,selected in [('primary_243',primary),('exposure_supplement_72',exposure)]:
        cohorts.append(dict(cohort=name,planned=len(selected),executed=sum(x['executed']=='True' for x in selected),
            valid=sum(x['valid_evidence']=='True' for x in selected),success=sum(x['success']=='True' for x in selected),
            first_attempt_valid=sum(x['first_attempt_valid']=='True' for x in selected),
            first_attempt_success=sum(x['first_attempt_success']=='True' for x in selected),
            startup_restarts=sum(x['startup_retry_applied']=='True' for x in selected)))
    summary=dict(cohorts=cohorts,total_planned=315,total_executed=sum(c['executed'] for c in cohorts),
        total_valid=sum(c['valid'] for c in cohorts),total_navigation_successes=sum(c['success'] for c in cohorts),
        additional_development_probe_attempts=6,additional_restoration_probe=True,
        exposure_payload_verified_runs=sum(t['verified'] for t in payload_audits),
        statistical_unit='complete_run',cohorts_combined_for_benefit_estimation=False,
        positive_navigation_benefit_established=False,stable_quality_generalization_established=False,
        scope='simulation_only_AMCL_navigation_with_multimodal_quality_scoring')
    (out/'completion.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary))


if __name__=='__main__':main()
