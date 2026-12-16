#!/usr/bin/python3
"""Create a self-contained interactive route comparison from selected trial logs."""
import argparse
import csv
import json
import math
from pathlib import Path
from analyze_guidance import read, records, digest


def simplify(points):
    path = []
    for point in points:
        if not path or math.dist(point, path[-1]) >= .08:
            path.append([round(v, 3) for v in point])
    return path


def export(root, report):
    worlds, runs = {}, {}
    with (report/'trials.csv').open() as f:
        for row in csv.DictReader(f):
            if row['stage'] != 'test' or row['selected'] != 'True':
                continue
            d = root/row['run_id']
            if digest(d/'result.json') != row['result_sha256']:
                raise ValueError('changed result')
            m, r = read(d/'manifest.json'), read(d/'result.json')
            worlds[m['map_id']] = {k: m['metadata'][k] for k in
                                   ('bounds', 'rectangles', 'degradation', 'start', 'goal')}
            plans = list(records(d/'plans.jsonl'))
            truth = list(records(d/'truth.jsonl'))
            legs = []
            for leg in r['leg_actions']:
                a, b = leg['mission_start'], leg['mission_end']
                first = next((p['points'] for p in plans if a <= p['t'] <= b and
                              p['frame'] == 'map' and len(p['points']) > 1), [])
                legs.append([simplify([p[:2] for p in first]),
                             simplify([[p['x'], p['y']] for p in truth if a <= p['t'] <= b])])
            key = '/'.join(row[k] for k in ('world', 'condition', 'seed', 'mode'))
            runs[key] = dict(legs=legs, ok=r['success'] and r['valid_evidence'],
                             error=r['position_error']['rmse_m'], distance=r['truth_path_length_m'],
                             seconds=r['mission_seconds'])
    payload = json.dumps(dict(worlds=worlds, runs=runs), allow_nan=False, separators=(',', ':'))
    (report/'routes.html').write_text(PAGE.replace('__DATA__', payload))


PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>前方选路实验 · 轨迹对照</title>
<style>
body{margin:auto;padding:2rem 4%;max-width:1000px;background:#f5f7fa;color:#172b3d;font:16px/1.55 system-ui,sans-serif}
h1{font-size:1.7rem;margin:.3rem 0}p{color:#405568;font-size:.94rem}nav{display:flex;gap:.7rem;flex-wrap:wrap;margin:1rem 0}
select{font:inherit;padding:.45rem;border:1px solid #b9cad7;background:white;border-radius:6px;color:inherit}
svg{background:white;border-radius:10px;max-height:54vh;width:100%;display:block}table{width:100%;border-collapse:collapse}
th,td{text-align:right;padding:.5rem .35rem;border-bottom:1px solid #d9e3ec}td:first-child,th:first-child{text-align:left}
label{cursor:pointer}i{display:inline-block;width:1.5rem;margin:0 .4rem .2rem;border-top:4px solid}
input{accent-color:#195986}small{letter-spacing:.08rem;color:#195986}main{overflow-x:auto}td{white-space:nowrap}
</style>
<small>ROS 2 · GAZEBO · NAV2</small><h1>前方选路实验</h1>
<p>选择同一任务，勾选下方方法以叠加路线。虚线为首条规划，实线为实际轨迹。橙色区域为传感器退化区。</p>
<nav>
<select aria-label="地图" id="world"><option value="fork_detour">南侧绕行</option><option value="fork_equal">对称隔墙</option></select>
<select aria-label="工况" id="cond"><option value="combined">联合退化</option><option value="normal">正常</option><option value="laser">激光退化</option><option value="visual">视觉退化</option></select>
<select aria-label="种子" id="seed"><option value="111">种子 111</option><option value="112">种子 112</option><option value="113">种子 113</option></select>
<select aria-label="方向" id="leg"><option value="0">去程</option><option value="1">返程</option></select>
<select aria-label="路线" id="display"><option value="2">全部轨迹</option><option value="1">实际行驶</option><option value="0">首条规划</option></select>
</nav>
<svg role="img" aria-label="俯视地图与轨迹" id="chart"></svg>
<main><table><thead><tr><th>方法</th><th>位置 RMSE / mm</th><th>路程 / m</th><th>用时 / s</th></tr></thead><tbody id="rows"></tbody></table></main>
<p>图中绿色圆点和黑色方块表示本程起终点。表格为整次往返的结果，时间为仿真秒。轨迹按约 8 厘米间距抽样。重合路线可单独勾选查看。</p>
<script>
const data=__DATA__;
const modes=['geometric','online','auto_map','auto_live','auto'];
const labels=['几何','在线栅格','地图预测','地图与实时','完整融合'];
const colors=['#485f75','#9133a0','#006bc0','#11836a','#c53531'];
const byId=id=>document.getElementById(id);
const val=id=>byId(id).value;
const enabled=new Set([0,3,4]);
function draw(){
 const {bounds,rectangles,degradation,start,goal}=data.worlds[val('world')];
 const [x,u,y,v]=bounds, leg=+val('leg'), svg=byId('chart');
 svg.setAttribute('viewBox',[x-.2,-v-.2,u-x+.4,v-y+.4].join(' '));
 function rect([a,b,c,d],fill){return `<rect x="${a}" y="${-d}" width="${b-a}" height="${d-c}" fill="${fill}"/>`}
 let out=val('cond')==='normal'?'':rect(degradation,'#ffe4bf');
 out+=rectangles.map(r=>rect(r,'#293d50')).join('');
 let table='';
 modes.forEach((mode,i)=>{
  const r=data.runs[[val('world'),val('cond'),val('seed'),mode].join('/')];
  const color=colors[i],checked=enabled.has(i);
  table+=`<tr><td><label><input type="checkbox" value="${i}" ${checked?'checked':''}><i style="color:${color}"></i>${labels[i]}</label></td>`;
  table+=r.ok?`<td>${(1000*r.error).toFixed(1)}</td><td>${r.distance.toFixed(2)}</td><td>${r.seconds.toFixed(2)}</td></tr>`:'<td colspan="3">未成功或证据无效</td></tr>';
  if(!checked || !r.legs[leg])return;
  r.legs[leg].forEach((points,k)=>{
   if(+val('display')!==2 && +val('display')!==k)return;
   const xy=points.map(([a,b])=>a+','+(-b)).join(' ');
   out+=`<polyline points="${xy}" fill="none" stroke="${color}" opacity=".85" stroke-linecap="round" stroke-width="${k ? .055 : .034}" stroke-dasharray="${k?'none':'.10 .085'}"/>`;
  });
 });
 const [a,b]=leg?[goal,start]:[start,goal];
 svg.innerHTML=out+`<circle cx="${a[0]}" cy="${-a[1]}" r=".13" fill="#0a9457"/><rect x="${b[0]-.12}" y="${-b[1]-.12}" width=".24" height=".24" fill="#0f1b2c"/>`;
 byId('rows').innerHTML=table;
}
document.addEventListener('change',event=>{
 const el=event.target;
 if(el.type==='checkbox'){ if(el.checked)enabled.add(+el.value);else enabled.delete(+el.value); }
 draw();
});
draw();
</script></html>"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('matrix', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    export(args.matrix, args.report)
