# 前方选路实机验证操作单

**先验证推荐能否改变真实路线，再判断换路是否值得。** 本方案按室内低速移动底盘、ROS 2 Humble、Nav2、AMCL、二维激光、RGB 相机和轮式里程计设计。当前只完成离线准备、参数加载与合成数据检查，尚无实机试验结果。

[36 次空白试验表](robot_trials.csv) · [生成配置和试验表](../scripts/prepare_robot_validation.py) · [离线计算定位误差](../scripts/score_robot_validation.py) · [仿真对照结果](automatic_guidance.md)

## 1. 场地与分工

- 由操作员负责导航和数据记录，另一名监护员全程看护现场及独立急停。按底盘手册核对制动、通信中断保护和急停，清空并隔离试验区。先在空旷处验证低速停车、取消目标和人工接管。用现场测得的停车距离、扫掠外廓及定位余量确定通道净宽和速度上限。可从 0.1 m/s 或更低的已批准速度试起，不能用示例速度、规划半径或软件代价层代替安全验证。[Nav2 Collision Monitor 的适用边界](https://docs.nav2.org/rolling/configuration_and_development/configuration_guide/core_servers/collision_monitor/configuring_collision_monitor_node/)
- 优先选现成环形走廊，或在约 12 m × 8 m 的封闭空地设置稳定、雷达可见的中央隔断。起点 S 和终点 G 分居两侧，岔路前留出足够的决策和停车空间。两路长度尽量接近，分别设置长平行墙与具备凹凸几何特征的墙面。仅加视觉海报不能验证激光 AMCL 的几何收益。禁止遮挡安全传感器或让人员充当动态障碍。
- 完成布置后建图、保存地图并切换到 AMCL 定位。标出 S、G、左右通道的中段判定线和统一起始朝向。用固定机位俯拍或外部定位记录实际过线通道。划分左右通道时固定采用从 S 面向 G 的视角。正式试验期间不移动场景、不更换地图、不调整权重。
- **有参考定位**时优先用动捕或覆盖全程的标定顶视相机跟踪车顶标记。用独立测量的控制点预先确定参考系到 map 的刚性变换，扣除标记到机器人基准点的安装偏移。用未参与标定的点验证静态误差，再用往返运行验证时间同步。建议参考误差小于拟验证效应的三分之一，时间差乘最大车速也应远小于该效应。记录标定残差，不按每次轨迹重新拟合。
- **没有参考定位**时保留选路、到达、人工干预、耗时和里程计估算路程。可用地面标记测最终停靠偏差。AMCL 协方差、里程计和终点偏差都不能替代全程定位真值。不要报告定位 RMSE 降幅。

## 2. 不接管导航的准备工作

在仓库根目录操作。保留机器人已有的驱动、急停链、传感器外参、足迹、控制器、速度限制和避障配置。先确认原生 Nav2 能在本场地完成任务。构建只执行一次。每个终端先加载 ROS 环境及机器人工作区，再加载本项目，使用同一个 ROS 域，所有实机节点关闭仿真时钟。

```bash
bash scripts/build_research_native.sh
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export PLAN="$PWD/local_runs/robot_day01"
```

正式场地尚未就绪时，可以用仓库地图预演离线配置生成。以下命令不启动 ROS 节点，生成的示例配置仅用于检查流程。

```bash
/usr/bin/python3 scripts/prepare_robot_validation.py \
  --map ros2_ws/src/quality_localization_benchmark/guidance_worlds/fork_equal/map.yaml \
  --start -4.8 0 --goal 4.8 0 --radius 0.32 --laser-range 10 \
  --output "$PWD/local_runs/robot_config_demo"
```

实机采集前先核对以下接口。根据底盘修改 base_link 或 base_footprint。适配器的 base_frame 必须与 /odom 的 child_frame_id 完全一致。

```bash
ros2 topic list -t
ros2 topic echo /odom --once --field child_frame_id
ros2 topic info /scan -v
ros2 topic info /camera/image_raw -v
ros2 topic info /amcl_pose -v
ros2 run tf2_ros tf2_echo map base_link
ros2 action info /navigate_to_pose
```

检查 map → odom → 机器人基准点 → 传感器的变换连续且每段只有一个发布源。核查 /scan、图像、里程计的频率和时间戳，核查 /map 与 /amcl_pose 的 QoS。静止时 AMCL 可能不持续更新，须在有运动的旁路阶段检查协方差新鲜度。[Nav2 坐标变换说明](https://docs.nav2.org/rolling/configuration_and_development/first_time_robot_setup_guide/transformation/setup_transforms/)

用现场地图和实际测量值替换下面的示例。脚本仅生成文件，不连接机器人。地图须为轴对齐 trinary 灰度地图。半径使用覆盖真实底盘外廓的保守规划半径，雷达量程用可靠有效量程。这里的坐标只用于示范。

```bash
/usr/bin/python3 scripts/prepare_robot_validation.py \
  --map "$HOME/maps/site.yaml" --start -4.8 0 --goal 4.8 0 \
  --radius 0.32 --laser-range 10 --output "$PLAN"
```

目录须为新目录。生成的 endpoints.json、preview.json、evaluator.yaml、online.yaml、auto_live.yaml、auto_map.yaml 和 trials.csv 同属一个方案，配置含绝对路径。脚本按 0.2 m 质量栅格进行离线预览，地图尺寸从现场图像计算。若找不到岔路或两条可达路线，先检查坐标、未知区域、实际通道和起终点。勿通过缩小真实足迹来通过检查。预览结果不能代替现场可通行性确认。

## 3. 接入与旁路检查

首次调试时从原车 Nav2 配置启动，不加载质量插件。保持驱动禁止运动，在不同终端依次运行以下节点。已有同名且同语义的定位输出时不要重复启动适配器。手工在 RViz 按实测起点设置 AMCL 初始位姿。

```bash
ros2 run quality_localization_benchmark localization_adapter --ros-args \
  -p publish_initial_pose:=false -p base_frame:=base_link
```

为每次任务选一个新编号。各终端中的 PLAN、RUN 和 MODE 应一致。预检可使用下列编号，正式任务从 trials.csv 取值。

```bash
export RUN=pilot_01 MODE=auto_live
mkdir -p "$PLAN/$RUN"
ros2 launch localization_quality real_machine.launch.py \
  params_file:="$PLAN/evaluator.yaml" target_frame:=map \
  scan_topic:=/scan image_topic:=/camera/image_raw \
  odom_topic:=/localization/estimated_odom mlp_enabled:=false \
  output_csv:="$PLAN/$RUN/quality.csv"
```

```bash
export RUN=pilot_01 MODE=auto_live
ros2 run quality_aware_navigation quality_cost_node --ros-args \
  --params-file "$PLAN/$MODE.yaml"
```

```bash
ros2 topic echo /localization/estimated_odom --once --field header
ros2 topic echo /localization_quality/quality_stats --once --field header
ros2 topic echo /quality_navigation/diagnostics --once
ros2 topic echo /localization_quality/navigation_cost --once --field metadata
```

确认两个 header 均为 map，质量统计帧持续刷新，已知格数随移动增加。自动模式应识别至少两条候选路，selected 有值，decision 不持续显示 waiting_goal、blocked 或 stale_pose_or_master。旁路阶段没有插件回执，master_fresh 为 False 属于预期。先由操作员在原车安全控制下走两条固定路线各 3 次，用中间经过点约束路线。只用于调试和预先确定两路实测误差排序，独立于正式 36 次试验。若排序不稳定，事先标注两路无明确优劣，不把某条通道记为优选。

实机入口默认目标坐标系是 odom，适配器默认会发送仿真初始位姿，以上命令已覆盖这两项。模块一使用规则融合。auto_live 内置的 1–3 秒误差预测头仍来自仿真，关闭模块一 MLP 不会关闭它。先旁路核查 future_max_m、sigma_xy 和两路传感器有效性。若持续缺失或误差明显失配，先用 auto_map 做工程联调，把 auto_live 结果标为未验证，不能静默替换正式方法。现有 build_survey 校验仿真世界元数据，暂不将仿真先验用于实机，也不把本次试验称为有历史的 auto 验证。

## 4. 对照组和闭环流程

| 组别 | 质量节点配置 | 全局质量插件 | 检验问题 |
|---|---|---|---|
| geometric | online.yaml，保留同样的传感器处理负载 | 关闭 | 原生几何规划表现如何 |
| online | online.yaml | 开启 | 原在线质量地图能否改变路线 |
| auto_live | auto_live.yaml | 开启 | 自动前瞻能否在岔路前引导选路 |

先复制原车的 Nav2 参数文件。按[插件接入说明](../ros2_ws/src/quality_nav2_layer/README.md)把 quality_layer 追加到 global_costmap 的原有 plugins 列表末尾，在同一层级增加下列配置。保留原有插件及其顺序，不改 local_costmap。geometric 组将 enabled 设为 false。每次切换后按原车流程重新配置或重启全局代价地图，并读取参数核实。

```yaml
quality_layer:
  plugin: quality_nav2_layer::QualityCostLayer
  enabled: true
  topic: /localization_quality/navigation_cost
  stale_timeout: 5.0
  stale_cost: 200
  unknown_cost: 140
  combination_method: saturating_add
```

1. 每次按试验表回到 S，恢复同一朝向和初始化流程。重启评估与质量节点，清除上次任务的窗口和决策。geometric 组使用 MODE=online。保存实际底盘、Nav2、质量参数及地图摘要。先用 3 次非正式低速单程逐组确认取消目标、人工接管和录包有效。
2. 开始记录，等待数据稳定。下列话题需按真实硬件修改。无独立参考时去掉 /reference/odom。参考定位须为独立测量的 nav_msgs/msg/Odometry，header.frame_id 为 map，child_frame_id 与估计一致，时间为采集时间。只接入记录器，禁止发布回导航 TF、AMCL 或质量节点。

```bash
ros2 bag record -s sqlite3 -o "$PLAN/$RUN/bag" \
  /tf /tf_static /map /scan /camera/image_raw /odom /amcl_pose \
  /localization/estimated_odom /laser_localization/odom /reference/odom \
  /localization_quality/metrics /localization_quality/quality_stats \
  /localization_quality/diagnostics /localization/adapter_diagnostics \
  /quality_navigation/diagnostics /localization_quality/navigation_cost \
  /localization_quality/navigation_cost/sources \
  /localization_quality/navigation_cost/applied /plan /cmd_vel
```

3. 另开终端运行下列检查。auto_live 在发目标前须看到新的 forecast/auto_live/outbound 回执，核对请求与回执的 header.stamp、metadata.layer 一致，并记录对应诊断帧的 selected。确认 master_fresh 为 True。online 不发布 forecast 回执，检查代价消息及插件参数即可。质量层只提供软代价，过期回退不会自动停车。

```bash
ros2 param get /global_costmap/global_costmap quality_layer.enabled
ros2 topic echo /localization_quality/navigation_cost/applied --once --field metadata
```

4. 使用原车已验证的 NavigateToPose 客户端发送与 endpoints.json 完全相同的 G 和固定目标朝向。优先直接调用动作，避免重新发布 /goal_pose 覆盖预先计算的端点。任务从发出该目标到收到最终动作结果，记录两端 ROS 时间戳，另记开始等待规划的时间。使用实机系统时钟时可在调用动作客户端前后记录 `date +%s.%N`，各组应使用同一方式并注明包含客户端开销。首次计划以 /plan 过线位置判定，实际路线用独立参考或固定机位判定。回到 S 的复位路程不计入试验。
5. 目标完成或终止后继续录制约 3 秒，停止录包，执行 `ros2 bag info "$PLAN/$RUN/bag"`。检查话题计数、图像同步和参考轨迹覆盖。保存运行结果、未到达原因、人工干预、碰撞、路径选择与实际时间。开始正式试验前估算剩余磁盘容量。
6. 遇人员进入、定位跳变、雷达异常、制动异常、持续振荡或偏离隔离区立即按现场规程停车并取消任务。先排查再继续。发目标后失败、接管或超时均保留并计入任务结果，不以重跑覆盖。任何碰撞暂停整轮试验。可选封路测试应单列，先停车、隔离并确认无人后再布置稳定障碍，禁止人员在车前临时穿行。

## 5. 复算和验收

正式计划为 12 个配对区组，每组 3 个方法各跑一次 S → G，共 36 次。分两场执行，每场覆盖 6 种执行顺序各一次。主对照预先指定 auto_live 对 online，geometric 作为工程基线。每次采用相同载荷、速度限制和到达容差。在 trials.csv 中按 run_id 逐行登记，success、manual_stop、collision 用 1 或 0，recommendation、plan_route、actual_route 统一记为左或右，无法判定留空。preview.json 中 routes 的索引从 0 起，运行时用诊断中的 selected 和实际骨架确认对应通道，不预设编号 0 代表左路。先以旁路实测耗时确定统一超时并写入记录，正式试验后不调整门槛。

有独立参考时，在已加载 ROS 环境的终端执行。START、END 取本次任务的 ROS 秒时间戳。

```bash
/usr/bin/python3 scripts/score_robot_validation.py "$PLAN/$RUN/bag" \
  --start "$START" --end "$END" > "$PLAN/$RUN/error.json"
```

工具只读未压缩的 SQLite bag。按消息源时间将两条轨迹插值到 20 Hz，不外推，不跨越大于 150 ms 的采样间隙。有效覆盖低于 95% 时不输出误差数值。它只验证时间、帧和覆盖率，参考独立性及测量精度需通过标定和现场接线确认。路程另以两组相同的轮里程计算法估算，注明来源，不把速度指令积分当实际路程。

| 问题 | 建议预先登记的判据 |
|---|---|
| 能否提前选路 | auto_live 至少 11/12 次在发目标前得到有效推荐和回执，记录推荐、首条规划与实际过线的一致率。另报相对 online 改变路线的配对次数。 |
| 是否提高定位精度 | 仅对成对成功且参考有效的任务计算 RMSE 和 P95。以配对区组重采样给出差值和 95% 区间。建议目标为平均 RMSE 降低至少 10%，区间上界低于零，且改善超过参考测量不确定度。 |
| 是否值得绕行 | 同时报出成功率、接管、碰撞、耗时和路程。建议目标为零碰撞、无额外接管、成功数不低于基线，平均路程和耗时增幅均不超过 10%。 |
| 如何报告未达标项 | 路线改变但误差未改善，只说明实现了选路干预。没有独立真值时只能报告导航行为。样本少、区间宽或结果依赖场景时限定结论，不能外推到其他地图。 |

上述阈值是本次小规模验证的建议值，不是硬件安全认证指标。建议第一天完成场地、标定、旁路 6 次与闭环预检 3 次，第二天分两场各完成 6 个区组，再复核数据。先完成单场地验证，再考虑独立新场地复验。
