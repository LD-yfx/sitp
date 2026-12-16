#!/usr/bin/python3
"""Post-hoc diagnostic against a development-only constant, with no model fitting.

The constant is an equal-run mean of D train labels, never chosen from T or E.
This offline scoring diagnostic is not an additional navigation treatment.
"""
import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import mean

import cv2
from quality_localization_benchmark.calibration import FEATURES,predict,validate_model


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',required=True)
    p.add_argument('--analysis',action='append',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();model_path=Path(args.model);report=validate_model(model_path)
    with (model_path.parent/'training_rows.csv').open(newline='') as stream:training=list(csv.DictReader(stream))
    means=defaultdict(list)
    for row in training:
        if row['split']=='train':means[row['run_id']].append(float(row['target']))
    constant=mean(mean(v) for v in means.values())
    storage=cv2.FileStorage(str(model_path),cv2.FILE_STORAGE_READ)
    model={k:storage.getNode(k).mat() for k in ('mean','scale','weight1','bias1','weight2','bias2')};storage.release()
    records=[]
    for analysis in args.analysis:
        for run in csv.DictReader((Path(analysis)/'runs.csv').open()):
            if run['valid_evidence']!='True' or run.get('pose_metrics_valid')!='True':continue
            trial=Path(run['evidence_path'])
            with (trial/'module_one.csv').open(newline='') as stream:
                features={float(r['timestamp']):r for r in csv.DictReader(stream)}
            pairs=[json.loads(line) for line in (trial/'quality_pairs.jsonl').read_text().splitlines()]
            selected=[p for p in pairs if p.get('pair_status')=='matched' and p['t'] in features]
            values=predict(model,[[float(features[p['t']][key]) for key in FEATURES] for p in selected])
            targets=[math.exp(-math.hypot(p['error_position_m']/.3,p['error_yaw_rad']/math.radians(10))) for p in selected]
            mlp_mse=mean((float(q)-y)**2 for q,y in zip(values,targets));constant_mse=mean((constant-y)**2 for y in targets)
            records.append(dict(cohort=Path(analysis).name,run_id=run['run_id'],phase=run['phase'],map_id=run['map_id'],
                condition=run['condition'],method=run['method'],n=len(selected),mlp_mse=mlp_mse,constant_mse=constant_mse,
                difference_mlp_minus_constant=mlp_mse-constant_mse,scope='offline scoring diagnostic; no navigation execution'))
    groups=defaultdict(list)
    for row in records:groups[(row['cohort'],row['phase'],row['map_id'],row['condition'])].append(row)
    aggregate=[dict(cohort=k[0],phase=k[1],map_id=k[2],condition=k[3],n_runs=len(v),
        mean_run_mlp_mse=mean(r['mlp_mse'] for r in v),mean_run_constant_mse=mean(r['constant_mse'] for r in v),
        mean_run_difference_mlp_minus_constant=mean(r['difference_mlp_minus_constant'] for r in v)) for k,v in sorted(groups.items())]
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    for name,rows in [('per_run.csv',records),('groups.csv',aggregate)]:
        with (out/name).open('x',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (out/'diagnostic.json').write_text(json.dumps(dict(model_sha256=report['model_sha256'],constant=constant,
        constant_origin='equal-run mean target of D seeds 0/1 only',training_run_count=len(means),
        model_parameters_changed=False,test_data_used_to_choose_constant=False,
        diagnostic_registered_after_primary_test=True,unit='complete_run',groups=aggregate),indent=2)+'\n')
    print(json.dumps(dict(output=str(out),runs=len(records),constant=constant)))


if __name__=='__main__':main()
