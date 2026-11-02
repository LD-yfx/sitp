#!/usr/bin/python3
"""Read-only bag audit: quality cost packets actually appear in Nav2 soft cells.

Uses source-stamped costmaps, fixed map geometry and only cells far from static
obstacle inflation. Truth and goal costs are not positioning performance inputs.
"""
import argparse
from bisect import bisect_right
import json
import math
from pathlib import Path
import shutil
import tempfile
import numpy as np


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--trial',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();trial=Path(args.trial);manifest=json.loads((trial/'manifest.json').read_text());result=json.loads((trial/'result.json').read_text())
    if manifest.get('scenario'):raise ValueError('Static geometry audit only; dynamic barriers require a time-varying mask')
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from nav2_msgs.msg import Costmap
    source=[];global_maps=[]
    with tempfile.TemporaryDirectory(prefix='sitp_costmap_audit_') as tmp:
        bag=Path(tmp)/'bag';shutil.copytree(trial/'bag',bag)
        reader=rosbag2_py.SequentialCompressionReader();reader.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id='sqlite3'),rosbag2_py.ConverterOptions('',''))
        reader.set_filter(rosbag2_py.StorageFilter(topics=['/localization_quality/navigation_cost','/global_costmap/costmap_raw']))
        while reader.has_next():
            topic,data,_=reader.read_next();msg=deserialize_message(data,Costmap)
            t=msg.header.stamp.sec+msg.header.stamp.nanosec*1.e-9
            (source if topic=='/localization_quality/navigation_cost' else global_maps).append((t,msg))
        del reader
    source.sort(key=lambda v:v[0]);times=[v[0] for v in source]
    checked=matched=near_known=near_known_matched=frames=zero=nonzero=0;lags=[]
    for t,g in global_maps:
        i=bisect_right(times,t)-1
        if i<0 or t-times[i]>.75:continue
        s=source[i][1]
        if g.header.frame_id!='map' or s.header.frame_id!='map':continue
        gm,sm=g.metadata,s.metadata
        xx,yy=np.meshgrid(np.arange(gm.size_x),np.arange(gm.size_y))
        wx=gm.origin.position.x+(xx+.5)*gm.resolution;wy=gm.origin.position.y+(yy+.5)*gm.resolution
        safe=np.ones(wx.shape,dtype=bool)
        for a,b,c,d in manifest['metadata']['rectangles']:
            dx=np.maximum(np.maximum(a-wx,wx-b),0);dy=np.maximum(np.maximum(c-wy,wy-d),0)
            safe &= np.hypot(dx,dy)>.85
        sx=np.floor((wx-sm.origin.position.x)/sm.resolution).astype(int);sy=np.floor((wy-sm.origin.position.y)/sm.resolution).astype(int)
        safe &= (sx>=0)&(sx<sm.size_x)&(sy>=0)&(sy<sm.size_y)
        if not np.any(safe):continue
        a=np.asarray(g.data,dtype=np.uint8).reshape(gm.size_y,gm.size_x)[safe]
        b=np.asarray(s.data,dtype=np.uint8).reshape(sm.size_y,sm.size_x)[sy[safe],sx[safe]]
        soft=(a<253)&(b<253);a=a[soft].astype(int);b=b[soft].astype(int)
        same=np.abs(a-b)<=1;checked+=len(a);matched+=int(same.sum());zero+=int((a==0).sum());nonzero+=int((a>0).sum());frames+=1;lags.append(t-times[i])
        varied=(b!=140)&(b>0);near_known+=int(varied.sum());near_known_matched+=int((same&varied).sum())
    enabled=result['navigation_parameters']['quality_layer_enabled']
    report=dict(run_id=result['run_id'],quality_layer_enabled=enabled,quality_cost_messages=len(source),global_costmap_messages=len(global_maps),
        paired_frames=frames,checked_free_cell_samples=checked,near_equal_source_global_soft_cells=matched,
        agreement_fraction=matched/checked if checked else None,positive_free_soft_cells=nonzero,zero_free_cells=zero,
        nondefault_quality_cost_cell_samples=near_known,nondefault_cost_agreement_fraction=near_known_matched/near_known if near_known else None,
        maximum_pair_source_lag_sec=max(lags) if lags else None,
        geometry_mask='global cell center > .85m from every static SDF rectangle; Nav2 inflation radius .6m',
        pairing='latest navigation_cost source stamp <= global costmap source stamp; lag<=.75s; identical map frame; nearest-cell raster',
        interpretation='Packet-level integration audit, not evidence of improved independent localization',
        effect_observed=bool(frames and checked and nonzero and enabled))
    with Path(args.output).open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps(report))


if __name__=='__main__':main()
