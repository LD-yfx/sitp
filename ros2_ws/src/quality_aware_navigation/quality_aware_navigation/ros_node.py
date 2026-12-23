"""ROS2 adapter for the same model used by the offline experiments."""
import math
import time
import hashlib
import json
from pathlib import Path
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.clock import Clock, ClockType
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from nav_msgs.msg import OccupancyGrid, Odometry
from geometry_msgs.msg import PoseWithCovarianceStamped, PoseStamped
from std_msgs.msg import Float32MultiArray
from nav2_msgs.msg import Costmap
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from quality_navigation_msgs.msg import QualityGrid as QualityGridMessage, QualityMetrics
from .grid import GridSpec, QualityGrid, load_module_one
from .model import CostModel, CostParameters
from .forecast import MODES, branch_indices, combine, predict, same_geometry
from .survey import aggregate, load_survey, votes
from .adaptive import AUTO, Sensors
from .guidance import Guidance, obstacle_mask


def stamp_seconds(stamp):
    if not 0 <= stamp.nanosec < 1_000_000_000:
        raise ValueError('timestamp nanosec must be in [0, 1000000000)')
    return float(stamp.sec) + float(stamp.nanosec)*1e-9


def spec_from_message(message):
    info=message.info
    if not math.isfinite(info.origin.position.z) or abs(info.origin.position.z)>1e-6:
        raise ValueError('quality grid origin must lie in the z=0 plane')
    q=info.origin.orientation
    norm=math.sqrt(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w)
    if not math.isfinite(norm) or abs(norm-1) > 1e-3 or abs(q.x)>1e-6 or abs(q.y)>1e-6:
        raise ValueError('quality grid origin must have a normalized planar orientation')
    yaw=2*math.atan2(q.z,q.w)
    return GridSpec(int(info.width),int(info.height),float(info.resolution),
                    info.origin.position.x,info.origin.position.y,yaw,message.header.frame_id)


def parse_statistics(message):
    spec=spec_from_message(message)
    grid=QualityGrid.empty(spec,message.statistics_mode)
    if message.statistics_mode not in ('cumulative','windowed'):
        raise ValueError('statistics topic requires cumulative or windowed data')
    n=len(message.indices)
    if any(len(getattr(message,key)) != n for key in ('mean','variance','sample_count','last_observed')):
        raise ValueError('statistics arrays have different lengths')
    indices=np.asarray(message.indices,dtype=np.int64)
    if np.any(indices >= spec.width*spec.height) or np.any(indices<0) or len(np.unique(indices)) != n:
        raise ValueError('statistics indices are repeated or outside the grid')
    grid.known.flat[indices]=True
    grid.mean.flat[indices]=message.mean
    grid.variance.flat[indices]=message.variance
    grid.count.flat[indices]=message.sample_count
    grid.last_observed.flat[indices]=[stamp_seconds(t) for t in message.last_observed]
    grid.validate()
    snapshot=stamp_seconds(message.header.stamp)
    if snapshot < 0 or np.any(grid.last_observed[grid.known] > snapshot+1e-6):
        raise ValueError('cell observations must not be later than their snapshot')
    return grid


def parse_mean_map(message):
    grid=QualityGrid.empty(spec_from_message(message),'mean_only')
    values=np.asarray(message.data,dtype=float)
    if values.size != grid.spec.width*grid.spec.height or np.any((values < -1)|(values > 100)):
        raise ValueError('mean quality data must contain -1 or 0..100 for every cell')
    values=values.reshape(grid.spec.shape)
    grid.known=values>=0
    grid.mean[grid.known]=values[grid.known]/100
    return grid.validate()


class QualityCostNode(Node):
    def __init__(self):
        super().__init__('quality_cost_node')
        defaults={
            'input_mode':'statistics', 'statistics_topic':'/localization_quality/quality_stats',
            'quality_map_topic':'/localization_quality/quality_map',
            'output_topic':'/localization_quality/navigation_cost',
            'mode':'full','beta':1.0,'gamma':1.0,'sample_scale':5.0,'age_scale':30.0,
            'unknown_risk':0.7,'max_cost':200,'mean_only_floor':0.7,
            'publish_period':0.5,'source_timeout':2.0,'stale_cost':200,
            'future_max_lead':0.2,'pending_wall_timeout':1.0,
            'csv_path':'','csv_as_of':-1.0,
            'forward_mode':'online', 'occupancy_topic':'/map', 'virtual_range':20.,
            'survey_path':'', 'score_id':'', 'evaluation_id':'', 'direction':'outbound',
            'branches_path':'', 'robot_radius':.32,
            'passage_gain':10., 'legacy_metrics':False,
        }
        for key,value in defaults.items():
            self.declare_parameter(key,value)
        p={key:self.get_parameter(key).value for key in defaults}
        if p['input_mode'] not in ('statistics','mean_only','csv'):
            raise ValueError('input_mode must be statistics, mean_only, or csv')
        if (not all(math.isfinite(p[key]) for key in ('publish_period','source_timeout','csv_as_of',
                                                     'future_max_lead','pending_wall_timeout'))
                or p['publish_period'] <= 0 or p['source_timeout'] <= 0 or not 0<=p['stale_cost']<=252
                or p['future_max_lead'] < 0 or p['pending_wall_timeout'] <= 0):
            raise ValueError('invalid timeouts or stale cost')
        self.settings=p
        runtime_path=Path(__file__).resolve()
        self.runtime_provenance={
            'runtime_module_path':str(runtime_path),
            'runtime_module_sha256':hashlib.sha256(runtime_path.read_bytes()).hexdigest(),
        }
        params=CostParameters(**{key:p[key] for key in CostParameters.__dataclass_fields__})
        self.model=CostModel(params,p['mode'])
        qos=QoSProfile(depth=1,reliability=ReliabilityPolicy.RELIABLE,durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.publisher=self.create_publisher(Costmap,p['output_topic'],qos)
        self.diagnostics=self.create_publisher(DiagnosticArray,'/quality_navigation/diagnostics',10)
        self.grid=None
        self.source_stamp=None
        self.last_receive=None
        self.last_now=None
        self.rejected=0
        self.accepted=0
        # One complete parsed snapshot, never an incremental update. Waiting
        # does not replace the accepted grid or refresh source/receipt freshness.
        self.pending=None
        self.deferred=0
        self.deferred_accepted=0
        self.pending_replaced=0
        self.pending_expired=0
        self.pending_rewind_dropped=0
        self.last_error='waiting_for_quality'
        self.input_invalid=False
        self.prediction = self.occupancy = self.covariance = self.survey = None
        self.history = {}
        self.guidance = self.pose = self.metrics = self.master = None
        self.auto = p['forward_mode'] in AUTO
        self.probes = None
        self.forward = p['forward_mode'] != 'online'
        if self.forward:
            if (not math.isfinite(p['passage_gain']) or p['passage_gain'] < 0 or
                    not math.isfinite(p['virtual_range']) or p['virtual_range'] <= 0 or
                    not math.isfinite(p['robot_radius']) or p['robot_radius'] < 0):
                raise ValueError('invalid passage gain, virtual range or robot radius')
            if (p['forward_mode'] not in MODES+AUTO or p['input_mode'] != 'statistics' or
                    p['mode'] not in ('linear', 'full')):
                raise ValueError('unsupported forecast configuration')
            self.branches = json.loads(Path(p['branches_path']).read_text()) if p['branches_path'] else None
            if p['survey_path']:
                if p['forward_mode'] not in ('history', 'fused', 'auto', 'auto_guarded', 'auto_nohead') or not self.branches:
                    raise ValueError('directional survey requires history/fused and two candidate branches')
                self.survey = load_survey(p['survey_path'], p['score_id'], p['evaluation_id'])
            elif p['forward_mode'] == 'history':
                raise ValueError('history requires a survey')
            self.sources = self.create_publisher(Costmap, p['output_topic']+'/sources', qos)
            self.create_subscription(OccupancyGrid, p['occupancy_topic'], self.on_occupancy, qos)
            if self.auto:
                if self.branches is not None:
                    ends = self.branches.get('endpoints') if isinstance(self.branches, dict) else None
                    if np.shape(ends) != (2, 2) or not np.isfinite(ends).all():
                        raise ValueError('automatic guidance requires two finite XY endpoints')
                self.head = json.loads(Path(__file__).with_name('horizons.json').read_text())
                self.create_subscription(Odometry, '/localization/estimated_odom', self.on_estimate, 10)
                self.create_subscription(PoseStamped, '/goal_pose', self.on_goal, 10)
                if p['legacy_metrics']:
                    self.create_subscription(Float32MultiArray, '/localization_quality/metrics', self.on_metrics, 10)
                else:
                    self.create_subscription(QualityMetrics, '/localization_quality/metrics_stamped',
                                             self.on_stamped_metrics, 10)
                self.create_subscription(Costmap, p['output_topic']+'/applied', self.on_master, 5)
            if self.auto or p['forward_mode'] == 'fused':
                self.create_subscription(PoseWithCovarianceStamped, '/amcl_pose', self.on_amcl, 10)
        if p['input_mode']=='statistics':
            self.subscription=self.create_subscription(QualityGridMessage,p['statistics_topic'],self.on_statistics,qos)
        elif p['input_mode']=='mean_only':
            self.subscription=self.create_subscription(OccupancyGrid,p['quality_map_topic'],self.on_mean,qos)
        else:
            self.grid=load_module_one(p['csv_path'])
            latest=float(self.grid.last_observed[self.grid.known].max(initial=0))
            self.source_stamp=latest if p['csv_as_of']<0 else p['csv_as_of']
            self.model.costs(self.grid,self.source_stamp)
            self.last_error='offline_frozen_source_clock'
        self.timer=self.create_timer(p['publish_period'],self.publish_cost)
        # ROS timers pause with /clock. A steady timer must still expire a
        # deferred sample if simulation pauses before its timestamp is reached.
        self.pending_timer=self.create_timer(0.02,self.flush_pending,
                                             clock=Clock(clock_type=ClockType.STEADY_TIME))

    def on_estimate(self, msg):
        stamp = stamp_seconds(msg.header.stamp)
        point = msg.pose.pose.position
        speed, turn = msg.twist.twist.linear.x, msg.twist.twist.angular.z
        if (self.grid and msg.header.frame_id == self.grid.spec.frame
                and all(map(math.isfinite, (point.x, point.y, speed, turn)))
                and (not self.pose or stamp >= self.pose[0])):
            self.pose = stamp, (point.x, point.y), speed, turn

    def on_goal(self, msg):
        if self.grid and msg.header.frame_id == self.grid.spec.frame and self.pose:
            p = msg.pose.position
            if math.isfinite(p.x) and math.isfinite(p.y):
                self.branches = dict(endpoints=[self.pose[1], [p.x, p.y]])
                self.guidance = None

    def on_metrics(self, msg):
        d = msg.data
        if len(d) >= 13:
            self.metrics = (self.get_clock().now().nanoseconds*1e-9,
                            *[d[i] if d[11+i] == 1 and 0 <= d[i] <= 1 else None for i in (0, 1)])

    def on_stamped_metrics(self, msg):
        now = self.get_clock().now().nanoseconds*1e-9
        try:
            stamp = stamp_seconds(msg.laser_stamp)
            image = stamp_seconds(msg.image_stamp)
        except ValueError:
            return
        if (stamp <= 0 or not 0 <= now-stamp <= .5 or
                (self.metrics is not None and stamp <= self.metrics[0])):
            return
        laser = msg.laser if msg.laser_valid and 0 <= msg.laser <= 1 else None
        visual = msg.visual if (msg.visual_valid and 0 < image <= stamp and
                                now-image <= .5 and 0 <= msg.visual <= 1) else None
        self.metrics = stamp, laser, visual, image

    def on_master(self, msg):
        if self.grid is None:
            return
        m = msg.metadata
        try:
            master = GridSpec(m.size_x, m.size_y, m.resolution, m.origin.position.x,
                              m.origin.position.y, frame=msg.header.frame_id)
            self.master = (stamp_seconds(m.update_time),
                           obstacle_mask(self.grid.spec, master, msg.data))
        except ValueError:
            self.master = None

    def automatic(self, direction, now):
        spec = self.prediction.spec
        mode = self.settings['forward_mode']
        if not self.branches:
            zero = np.zeros(spec.shape, np.uint8)
            return zero, zero, dict(forward_mode=mode, decision='waiting_goal')
        if not self.guidance or self.active_direction != direction:
            endpoints = self.branches['endpoints']
            if direction == 'return':
                endpoints = endpoints[::-1]
            layers = None
            if self.survey:
                layers = votes(self.survey, self.prediction, self.occupancy[0], direction)
            self.guidance = Guidance(self.prediction, endpoints, mode, layers, self.head)
            self.active_direction = direction
        sensors = Sensors()
        position = None
        if self.pose and 0 <= now-self.pose[0] <= 1.:
            position = spec.world_cell(*self.pose[1])
            sensors.speed, sensors.turn = self.pose[2:]
        if self.metrics and 0 <= now-self.metrics[0] <= .5:
            sensors.age = now-self.metrics[0]
            sensors.laser, sensors.visual = self.metrics[1:3]
            if len(self.metrics) == 4:
                sensors.visual_age = now-self.metrics[3]
                if sensors.visual_age > .5:
                    sensors.visual = None
        if self.covariance and 0 <= now-self.covariance[0] <= 1.:
            sensors.sigma, sensors.yaw_sigma = self.covariance[1:]
        obstacles = None
        if self.master and 0 <= now-self.master[0] <= 1. and self.master[1].shape == spec.shape:
            obstacles = self.master[1]
        costs, sources, info = self.guidance.update(self.grid, now, sensors, position, obstacles,
                                                    self.settings['passage_gain'])
        info['master_fresh'] = obstacles is not None
        info['metrics_age_s'] = now-self.metrics[0] if self.metrics else None
        info['visual_age_s'] = sensors.visual_age
        if not position or (self.master and obstacles is None):
            costs.fill(0)
            info['decision'] = 'stale_pose_or_master'
        return costs, sources, info

    def on_occupancy(self, msg):
        self.occupancy = self.prediction = self.probes = None
        self.history.clear()
        try:
            spec = spec_from_message(msg)
            if len(msg.data) != spec.width*spec.height:
                raise ValueError('invalid occupancy map size')
            self.occupancy = spec, np.asarray(msg.data)
        except ValueError as error:
            self.last_error = str(error)

    def on_amcl(self, msg):
        cov = msg.pose.covariance
        if (self.grid is not None and msg.header.frame_id == self.grid.spec.frame
                and math.isfinite(cov[0]+cov[7])
                and min(cov[0], cov[7]) >= 0):
            stamp = stamp_seconds(msg.header.stamp)
            if not self.covariance or stamp > self.covariance[0]:
                self.covariance = (stamp, math.sqrt(cov[0]+cov[7]),
                                   math.sqrt(cov[35]) if 0 <= cov[35] < math.inf else None)

    def forecast(self, now):
        if self.occupancy is None:
            raise ValueError('waiting for occupancy map')
        spec = self.grid.spec
        direction = self.get_parameter('direction').value
        if direction not in ('outbound', 'return'):
            raise ValueError('invalid survey direction')
        if self.prediction is None or not same_geometry(spec, self.prediction.spec):
            self.history.clear()
            self.guidance = self.master = None
            if not self.auto and self.branches:
                self.probes = branch_indices(spec, self.branches)
            self.prediction = predict(spec, *self.occupancy, max_range=self.settings['virtual_range'],
                                      radius=self.settings['robot_radius'])
        if self.auto:
            costs, sources, info = self.automatic(direction, now)
            info.update(direction=direction, occupancy_digest=self.prediction.fingerprint)
            return costs, sources, info
        if self.survey and direction not in self.history:
            self.history[direction] = aggregate(self.survey, self.prediction, self.occupancy[0],
                                                direction, self.model)
        sigma = None
        if self.covariance and 0 <= now-self.covariance[0] <= 1.:
            sigma = self.covariance[1]
        costs, sources, info = combine(self.model, self.grid, now, self.settings['forward_mode'],
                                       self.prediction, self.history.get(direction), self.probes, sigma,
                                       self.settings['passage_gain'])
        info.update(direction=direction, occupancy_digest=self.prediction.fingerprint)
        return costs, sources, info

    def observe_clock(self,now):
        if (self.last_now is not None and now<self.last_now-0.001
                and self.settings['input_mode']!='csv'):
            self.grid=None
            self.source_stamp=None
            self.last_receive=None
            self.pending_rewind_dropped+=int(self.pending is not None)
            self.pending=None
            self.input_invalid=False
            self.covariance = self.guidance = self.master = self.pose = self.metrics = None
            self.last_error='clock_rewound_waiting_for_new_snapshot'
        self.last_now=now

    def reject(self,error):
        self.rejected+=1
        self.last_error=str(error)
        self.input_invalid=True
        self.get_logger().warning('Rejected quality snapshot: '+str(error))

    def accept(self,grid,stamp,received,now):
        if self.source_stamp is not None and stamp<=self.source_stamp:
            raise ValueError('duplicate or out-of-order quality snapshot')
        if stamp>now+1e-6:
            raise ValueError('snapshot in future; source and consumer clocks must match')
        if (grid.statistics_mode != 'mean_only' and
                np.any(grid.last_observed[grid.known] > now+1e-6)):
            raise ValueError('cell observations are in the consumer future')
        self.grid=grid
        self.source_stamp=stamp
        self.last_receive=received
        self.accepted+=1
        self.last_error=''
        self.input_invalid=False
        if self.pending is not None and self.pending[1]<=stamp:
            self.pending=None

    def flush_pending(self):
        now=self.get_clock().now().nanoseconds*1e-9
        self.observe_clock(now)
        if self.pending is None:return
        grid,stamp,received=self.pending
        if time.monotonic()-received>=self.settings['pending_wall_timeout']:
            self.pending=None
            self.pending_expired+=1
            self.reject('pending snapshot expired before consumer clock caught up')
        elif stamp<=now+1e-6:
            self.pending=None
            try:
                # Keep the original receive time and all cell observation times.
                self.accept(grid,stamp,received,now)
                self.deferred_accepted+=1
            except (ValueError,TypeError,OverflowError) as error:
                self.reject(error)

    def receive(self,message,parser):
        try:
            stamp=stamp_seconds(message.header.stamp)
            now=self.get_clock().now().nanoseconds*1e-9
            self.observe_clock(now)
            received=time.monotonic()
            if stamp<0 or stamp>now+self.settings['future_max_lead']+1e-6:
                raise ValueError('snapshot in future beyond bounded clock wait, or negative timestamp')
            if self.source_stamp is not None and stamp<=self.source_stamp:
                raise ValueError('duplicate or out-of-order quality snapshot')
            grid=parser(message)
            if stamp>now+1e-6:
                if self.pending is not None:
                    if stamp<=self.pending[1]:
                        raise ValueError('duplicate or out-of-order pending snapshot')
                    self.pending_replaced+=1
                self.pending=(grid,stamp,received)
                self.deferred+=1
                return
            self.accept(grid,stamp,received,now)
        except (ValueError,TypeError,OverflowError) as error:
            self.reject(error)

    def on_statistics(self,message):
        self.receive(message,parse_statistics)

    def on_mean(self,message):
        self.receive(message,parse_mean_map)

    def publish_cost(self):
        self.flush_pending()
        now_msg=self.get_clock().now()
        now=now_msg.nanoseconds*1e-9
        self.observe_clock(now)
        state='waiting_for_quality'
        details = {}
        if self.grid is not None:
            offline=self.settings['input_mode']=='csv'
            stale=not offline and (self.input_invalid or now-self.source_stamp>self.settings['source_timeout'] or
                                   time.monotonic()-self.last_receive>self.settings['source_timeout'])
            try:
                sources = None
                if self.forward and not stale:
                    costs, sources, details = self.forecast(now)
                else:
                    costs=self.model.costs(self.grid,self.source_stamp if offline else now)
                if stale:
                    costs=np.maximum(costs,self.settings['stale_cost']).astype(np.uint8)
                spec=self.grid.spec
                message=Costmap()
                message.header.stamp=now_msg.to_msg()
                message.header.frame_id=spec.frame
                message.metadata.map_load_time=message.header.stamp
                message.metadata.update_time=message.header.stamp
                message.metadata.layer='localization_quality_soft_cost'
                if sources is not None:
                    message.metadata.layer = 'forecast/{forward_mode}/{direction}/{decision}'.format(**details)
                message.metadata.resolution=float(spec.resolution)
                message.metadata.size_x=spec.width
                message.metadata.size_y=spec.height
                message.metadata.origin.position.x=float(spec.origin_x)
                message.metadata.origin.position.y=float(spec.origin_y)
                message.metadata.origin.orientation.z=math.sin(spec.yaw/2)
                message.metadata.origin.orientation.w=math.cos(spec.yaw/2)
                message.data=costs.ravel().tolist()
                self.publisher.publish(message)
                if sources is not None:
                    self.sources.publish(Costmap(header=message.header, metadata=message.metadata,
                                                 data=sources.ravel().tolist()))
                state=('offline_frozen_source_clock' if offline else 'source_stale_conservative_fallback' if stale else self.grid.statistics_mode)
            except ValueError as error:
                self.last_error=str(error)
                state='invalid_quality_snapshot'
        diagnostic=DiagnosticStatus()
        diagnostic.name='quality_navigation/cost_mapping'
        diagnostic.level=DiagnosticStatus.OK if state in ('cumulative','windowed') else DiagnosticStatus.WARN
        diagnostic.message=state
        diagnostic.values=[KeyValue(key=k,value=str(v)) for k,v in {
            'accepted':self.accepted,'rejected':self.rejected,'last_error':self.last_error,
            'pending':int(self.pending is not None),'deferred':self.deferred,
            'deferred_accepted':self.deferred_accepted,'pending_replaced':self.pending_replaced,
            'pending_expired':self.pending_expired,'pending_rewind_dropped':self.pending_rewind_dropped,
            'model':self.model.mode,'input_mode':self.settings['input_mode'],
            'known_cells':int(self.grid.known.sum()) if self.grid is not None else 0,
            'source_stamp':self.source_stamp,'semantics':'soft_cost_not_occupancy_or_failure_probability',
            **self.runtime_provenance, **details,
        }.items()]
        array=DiagnosticArray()
        array.header.stamp=now_msg.to_msg()
        array.status=[diagnostic]
        self.diagnostics.publish(array)


def main(args=None):
    rclpy.init(args=args)
    node=None
    try:
        node=QualityCostNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
