#!/usr/bin/python3
"""Read-only live DDS endpoints and simulation-clock parameters."""
import argparse
import json
import os
from pathlib import Path
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--domain', type=int, required=True); parser.add_argument('--output', required=True)
    args = parser.parse_args(); os.environ['ROS_DOMAIN_ID'] = str(args.domain); os.environ['ROS_LOCALHOST_ONLY'] = '1'
    import rclpy
    from rclpy.parameter import Parameter
    from rcl_interfaces.srv import GetParameters
    rclpy.init()
    node = rclpy.create_node('independent_architecture_audit', parameter_overrides=[Parameter('use_sim_time', value=True)])
    try:
        until = time.monotonic()+2
        while time.monotonic() < until:rclpy.spin_once(node, timeout_sec=.05)
        report = dict(domain=args.domain, source_time=node.get_clock().now().nanoseconds*1.e-9, topics={}, parameters={})
        for topic in ('/cmd_vel', '/clock', '/odom', '/ground_truth/odom', '/amcl_pose', '/scan', '/sim/scan',
                      '/front_camera/image_raw', '/camera/image_raw', '/localization_quality/quality_stats', '/tf', '/tf_static'):
            def describe(e):
                return dict(node=e.node_name, namespace=e.node_namespace, type=e.topic_type, gid=bytes(e.endpoint_gid).hex())
            report['topics'][topic] = dict(publishers=[describe(e) for e in node.get_publishers_info_by_topic(topic)],
                                           subscribers=[describe(e) for e in node.get_subscriptions_info_by_topic(topic)])
        for name in ('amcl', 'controller_server', 'planner_server', 'bt_navigator', 'realtime_evaluator',
                     'quality_cost_node', 'localization_adapter', 'sensor_bridge', 'robot_state_publisher', 'tf_authority_audit'):
            client = node.create_client(GetParameters, '/'+name+'/get_parameters')
            if not client.wait_for_service(timeout_sec=1.):
                report['parameters'][name] = dict(status='unavailable_during_snapshot'); continue
            request = GetParameters.Request(); request.names = ['use_sim_time']
            future = client.call_async(request)
            rclpy.spin_until_future_complete(node, future, timeout_sec=1.)
            response = future.result() if future.done() else None
            report['parameters'][name] = dict(use_sim_time=response.values[0].bool_value if response else None)
            node.destroy_client(client)
        owners = report['topics']['/cmd_vel']['publishers']
        report['cmd_vel_unique_nav2_controller'] = len(owners) == 1 and owners[0]['node'] == 'controller_server'
        report['all_queried_online_nodes_use_sim_time'] = all(r.get('use_sim_time') is True for r in report['parameters'].values())
        output = Path(args.output); output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('x') as stream:json.dump(report, stream, indent=2);stream.write('\n')
        print(json.dumps(dict(output=str(output), source_time=report['source_time'],
            command_owner_valid=report['cmd_vel_unique_nav2_controller'],
            simulation_clock_valid=report['all_queried_online_nodes_use_sim_time'])))
    finally:
        node.destroy_node(); rclpy.shutdown()


if __name__ == '__main__':main()
