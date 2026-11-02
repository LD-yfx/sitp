#!/usr/bin/python3
"""Run clean build -> D24 -> frozen T192/E27 -> 72 exposure cases -> reports.

Pass --resume to reuse sealed runs and models. No task failure is retried here;
each recorded infrastructure startup failure may be restarted once with unchanged inputs.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', required=True); parser.add_argument('--output', required=True)
    parser.add_argument('--workers', type=int, choices=(1, 2), default=2)
    parser.add_argument('--resume', action='store_true'); parser.add_argument('--plan-only', action='store_true')
    args = parser.parse_args(); module = Path(__file__).resolve().parents[1]
    workspace, output = Path(args.workspace).resolve(), Path(args.output).resolve()
    if args.plan_only:
        print(json.dumps(dict(development=24, static_main=96, mapping_ablations=72, fusion_baseline=24,
            dynamic=27, primary_total=243, exposure_supplement=72, total=315, supplementary_development_probes=6, workspace=str(workspace), output=str(output), workers=args.workers), indent=2));return
    if output.exists() and not args.resume:raise FileExistsError('Use a new output or explicit --resume')
    output.mkdir(parents=True, exist_ok=True)
    session = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    logs = output/'pipeline_logs'/session; logs.mkdir(parents=True, exist_ok=False)
    environment = dict(os.environ, SITP_RESEARCH_WS=str(workspace), SITP_SIM_RESULTS=str(output),
                       OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    wrapper = module/'integration/reproduce_simulation_v2.sh'
    index = 0
    def command(argv, allow_completed_failure=False):
        nonlocal index
        index += 1
        (logs/f'{index:02d}.command.json').write_text(json.dumps(argv, indent=2)+'\n')
        (output/'pipeline_state.json').write_text(json.dumps(dict(stage=index,command=argv,status='running'))+'\n')
        with (logs/f'{index:02d}.log').open('x') as stream:
            p = subprocess.run(argv, cwd=module, env=environment, stdout=stream, stderr=subprocess.STDOUT)
        if p.returncode and not allow_completed_failure:raise RuntimeError(f'Stage {index} failed ({p.returncode}); inspect {logs}')
        return p.returncode
    def stage(name, *flags, **kwargs):return command(['bash', str(wrapper), name, *map(str, flags)], **kwargs)
    def installed_in(selected_workspace,script,*flags):
        return command(['bash', '-c',
            'source /opt/ros/humble/setup.bash; source "$1/install/setup.bash"; shift; exec /usr/bin/python3 "$@"',
            '_', str(selected_workspace), str(script), *map(str, flags)])
    def installed(script,*flags):return installed_in(workspace,script,*flags)
    stage('preflight')
    if not args.resume or not (workspace/'install/setup.bash').exists():stage('build')
    command(['bash', '-c',
        'set -e; source /opt/ros/humble/setup.bash; source "$1/install/setup.bash"; cd "$1"; '
        'export PATH="/usr/bin:/bin:$PATH"; colcon test --executor sequential --event-handlers console_direct+; colcon test-result --verbose',
        '_', str(workspace)])
    # All Python checks remain enabled. Missing historical optional archives are
    # reported by pytest; missing runtime dependencies remain collection errors.
    stage('test')
    smoke = output/'smoke_rule'
    if not (smoke/'result.json').exists():stage('run','--map-id','dev_asymmetric','--phase','smoke',
        '--method','geometric','--fusion','rule','--seed','0','--output',smoke)
    development = output/'development'
    if not (development/'manifest.json').exists():stage('freeze','calibration',development,'--workers',args.workers)
    stage('execute','--campaign',development,'--smoke-report',smoke/'result.json','--resume',allow_completed_failure=True)
    retry_root = output/'development_startup_retries'
    if not (retry_root/'retries.json').exists():
        installed(module/'integration/retry_startup_failures.py','--campaign',development,'--output',retry_root)
    selected = output/'development_selected'
    if not (selected/'selection.json').exists():
        installed(module/'integration/prepare_development_selection.py','--campaign',development,
                  '--retry-root',retry_root,'--output',selected)
    model = output/'model/amcl_quality.yaml'
    if not model.exists():stage('calibrate','--data-root',selected,'--output',model.parent)
    environment['SITP_CALIBRATED_MODEL'] = str(model)
    full_smoke = output/'smoke_full'
    if not (full_smoke/'result.json').exists():stage('run','--map-id','dev_asymmetric','--phase','smoke',
        '--method','full','--fusion','amcl_mlp','--model-path',model,'--seed','0','--output',full_smoke)
    if not (output/'development_full_block_plan.json').exists():
        installed(module/'experiments/prepare_development_event_probes.py','--model-path',model,'--output',output)
    for phase, domain, port in [('test',85,11585), ('dynamic',87,11587)]:
        campaign = output/phase
        if not (campaign/'manifest.json').exists():stage('freeze',phase,campaign,
            '--workers',args.workers,'--ros-domain',domain,'--gazebo-port',port)
    for phase in ('test','dynamic'):
        stage('execute','--campaign',output/phase,'--smoke-report',full_smoke/'result.json',
              '--resume',allow_completed_failure=True)
    retry_roots=[]
    for phase in ('test','dynamic'):
        retry_root=output/(phase+'_startup_retries')
        if not (retry_root/'retries.json').exists():
            installed(module/'integration/retry_startup_failures.py','--campaign',output/phase,'--output',retry_root)
        retry_roots.append(retry_root)
    installed(module/'experiments/run_development_event_probes.py','--root',output,'--model-path',model)
    exposure_workspace=workspace.parent/'exposure_ros2_ws'/'ros2_ws'
    exposure=output/'exposure_supplement'
    if not (exposure/'manifest.json').exists():
        command(['/usr/bin/python3',str(module/'integration/prepare_exposure_supplement.py'),
            '--base-workspace',str(workspace),'--workspace',str(exposure_workspace),
            '--model-path',str(model),'--output',str(exposure)])
    command(['bash','-c','set -e; source /opt/ros/humble/setup.bash; source "$1/install/setup.bash"; shift; '
        'export PATH=/usr/bin:/bin:$PATH; exec /usr/bin/python3 -m quality_localization_benchmark.campaign "$@"',
        '_',str(exposure_workspace),'execute','--campaign',str(exposure),'--smoke-report',str(full_smoke/'result.json'),'--resume'],
        allow_completed_failure=True)
    exposure_retries=output/'exposure_startup_retries'
    if not (exposure_retries/'retries.json').exists():
        installed_in(exposure_workspace,module/'integration/retry_startup_failures.py','--campaign',exposure,'--output',exposure_retries)
    installed_in(exposure_workspace,module/'experiments/analyze_independent_campaigns.py','--campaign',exposure,
        '--output',output/('exposure_first_attempts_'+session))
    installed_in(exposure_workspace,module/'experiments/analyze_independent_campaigns.py','--campaign',exposure,
        '--retry-root',exposure_retries,'--output',output/('exposure_resolved_'+session))
    reports = output/('reports_first_attempts_'+session)
    installed(module/'experiments/analyze_independent_campaigns.py', '--campaign',development,
        '--campaign',output/'test','--campaign',output/'dynamic','--output',reports)
    resolved=output/('reports_resolved_'+session)
    installed(module/'experiments/analyze_independent_campaigns.py','--campaign',development,
        '--campaign',output/'test','--campaign',output/'dynamic','--retry-root',retry_roots[0],
        '--retry-root',retry_roots[1],'--output',resolved)
    installed(module/'experiments/recompute_independent_metrics.py','--data-root',output,
        '--output',output/('metric_recomputation_'+session+'.json'))
    (output/'pipeline_state.json').write_text(json.dumps(dict(status='analysis_completed',report=str(reports),
        warning='Completion and validity are per-run evidence fields; this status does not imply every navigation succeeded.'))+'\n')
    print(json.dumps(dict(output=str(output), report=str(reports))))


if __name__ == '__main__':main()
