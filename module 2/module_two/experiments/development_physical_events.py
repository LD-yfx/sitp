#!/usr/bin/python3
"""Fixed development-only Gazebo barrier; no pose, truth, Q or control input.

Epoch comes from the recorder's first goal-request timestamp. Event geometry and
time were registered before execution; no run outcome selects the disturbance.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial', required=True); parser.add_argument('--domain', type=int, required=True)
    parser.add_argument('--plan', required=True)
    args = parser.parse_args(); os.environ['ROS_DOMAIN_ID'] = str(args.domain); os.environ['ROS_LOCALHOST_ONLY'] = '1'
    import rclpy
    from rclpy.parameter import Parameter
    from rclpy.clock import Clock, ClockType
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    from gazebo_msgs.srv import SpawnEntity, DeleteEntity
    from std_srvs.srv import Empty
    from std_msgs.msg import String
    from quality_localization_benchmark.dynamics import EventSchedule, obstacle_sdf, PausedGazeboMutation
    plan = json.loads(Path(args.plan).read_text()); trial = Path(args.trial)
    config = dict(version=1, scenario='partial_block', map_id=plan['map_id'],
                  model_name='development_fixed_barrier', rectangles=plan['events'][0]['rectangles'],
                  activation_offset_sec=8., release_offset_sec=28.)
    rclpy.init(); node = rclpy.create_node('development_physical_events',
        parameter_overrides=[Parameter('use_sim_time', value=True)])
    schedule = EventSchedule(config); pending = None
    spawn = node.create_client(SpawnEntity, '/spawn_entity'); remove = node.create_client(DeleteEntity, '/delete_entity')
    pause = node.create_client(Empty, '/pause_physics'); resume = node.create_client(Empty, '/unpause_physics')
    pub = node.create_publisher(String, '/benchmark/events', QoSProfile(depth=1,
        reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    wall_clock = Clock(clock_type=ClockType.STEADY_TIME)
    def now():return node.get_clock().now().nanoseconds*1.e-9
    def publish():
        state = schedule.state(now()); state.update(scope=plan['scope'],
            runtime_module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            preregistered_plan_sha256=hashlib.sha256(Path(args.plan).read_bytes()).hexdigest())
        message = String(); message.data = json.dumps(state, separators=(',', ':')); pub.publish(message)
    def step():
        nonlocal pending
        t = now()
        if schedule.epoch is None:
            path = trial/'events.jsonl'
            for line in path.read_text().splitlines() if path.exists() else []:
                try:r = json.loads(line)
                except json.JSONDecodeError:continue
                if r.get('event') == 'nav2_goal_requested':schedule.start(r['t']);break
            if schedule.epoch is None:return
        if pending:
            if not pending.poll():return
            pending = None; publish(); t = now()
        index = schedule.next_due(t)
        if index is None:return
        client = spawn if index == 0 else remove
        if not all(c.service_is_ready() for c in (client, pause, resume)):
            if t-(schedule.epoch+schedule.events[index]['offset_sec']) > .5:
                schedule.failed_without_request(index, t, 'gazebo_service_unavailable');publish()
            return
        if index == 0:
            request = SpawnEntity.Request(); request.name = config['model_name']; request.xml = obstacle_sdf(config)
            request.initial_pose.orientation.w = 1.; request.reference_frame = 'world'
        else:request = DeleteEntity.Request();request.name = config['model_name']
        def request_phase(phase):
            if phase == 'pause':return pause.call_async(Empty.Request())
            if phase == 'resume':return resume.call_async(Empty.Request())
            return client.call_async(request)
        schedule.requested(index, t)
        pending = PausedGazeboMutation(schedule, index, request_phase, now); publish()
    node.create_timer(.01, step, clock=wall_clock);node.create_timer(.1, publish, clock=wall_clock)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:node.destroy_node();rclpy.try_shutdown()


if __name__ == '__main__':main()
