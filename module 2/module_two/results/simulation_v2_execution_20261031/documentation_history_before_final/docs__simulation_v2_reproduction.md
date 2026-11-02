# 全仿真 v2 复现

从本文件所在 module_two 目录执行。当前交付中新增的是候选实现与测试证据；没有新独立仿真数据或正式校准模型。历史代理模型仍保存在原位置，只作历史成果。

## 环境与构建

目标环境 Ubuntu 22.04、ROS2 Humble、Gazebo Classic 11。依赖包括：

```bash
sudo apt-get install python3-colcon-common-extensions python3-pytest python3-numpy \
  python3-scipy python3-matplotlib python3-opencv rsync \
  ros-humble-navigation2 ros-humble-nav2-bringup ros-humble-gazebo-ros-pkgs \
  ros-humble-xacro ros-humble-cv-bridge ros-humble-rosbag2 \
  ros-humble-rosbag2-compression-zstd ros-humble-tf2-geometry-msgs
bash integration/reproduce_simulation_v2.sh preflight
```

预检必须报告本机通信可用、依赖存在。当前沙箱的Gazebo启动失败记录见本轮preflight，依赖安装也尚未执行；需要在允许Gazebo正常访问本机接口、已具备依赖的执行环境继续。预检不改变系统权限或安装依赖。

```bash
export SITP_RESEARCH_WS="$HOME/sitp_simulation_v2_clean/ros2_ws"
bash integration/reproduce_simulation_v2.sh build
source /opt/ros/humble/setup.bash
source "$SITP_RESEARCH_WS/install/setup.bash"
cd "$SITP_RESEARCH_WS"
colcon test --event-handlers console_direct+
colcon test-result --verbose
```

新工作区路径可确保从干净目录构建。脚本固定系统Python及系统fmt/yaml库，避免Conda污染ROS链接。模块一机器人资源从包内或ament索引定位，不需要module_one_reference。`core-build-test`是缺少colcon/Nav2时的**局部**CMake构建和测试入口，不能替代完整工作区构建。

回到module_two，执行`bash integration/reproduce_simulation_v2.sh test`可运行完整Python检查。缺少Nav2消息时仍保留收集错误；历史27张地图缺失的既有检查仍保留为skip。不能据局部检查宣称全套验收通过。

## 开发数据、训练与冻结

```bash
CAMPAIGN_ROOT="$HOME/sitp_sim_v2_campaigns"
bash integration/reproduce_simulation_v2.sh run \
  --map-id dev_asymmetric --condition normal --method geometric --fusion rule \
  --phase smoke --seed 0 --output "$CAMPAIGN_ROOT/smoke_rule"
bash integration/reproduce_simulation_v2.sh freeze calibration "$CAMPAIGN_ROOT/development"
bash integration/reproduce_simulation_v2.sh execute \
  --campaign "$CAMPAIGN_ROOT/development" --smoke-report "$CAMPAIGN_ROOT/smoke_rule/result.json"
bash integration/reproduce_simulation_v2.sh calibrate \
  --data-root "$CAMPAIGN_ROOT/development/runs" --output "$CAMPAIGN_ROOT/model_v2"
export SITP_CALIBRATED_MODEL="$CAMPAIGN_ROOT/model_v2/amcl_quality.yaml"
```

24个完整开发运行全部有独立定位、实际模块一CSV、配对误差、架构记录和原始bag时才训练。种子0/1训练、2验证，训练/验证均按完整运行等权。若有失败/无效采集，先保留并按协议确定原因和版本；校准器不会把缺失或无效运行静默删掉。不得用测试数据补开发数据或重训选优。

检查模型报告中的逐运行MLP和规则损失、负结果及验证集表现，再冻结研究结论范围与参数。训练器是标量质量回归，不是视觉/激光融合定位。在线`amcl_mlp`没有真值输入；原始`Q_l/Q_v`用于可解释性分析。该模式下`w_laser=1,w_visual=0`表示AMCL的传感器输入，不能解释为网络归因或多模态位姿融合权重。

```bash
bash integration/reproduce_simulation_v2.sh run \
  --map-id dev_asymmetric --condition laser --method full \
  --fusion amcl_mlp --model-path "$SITP_CALIBRATED_MODEL" \
  --phase smoke --seed 0 --output "$CAMPAIGN_ROOT/smoke_mlp"
bash integration/reproduce_simulation_v2.sh freeze test "$CAMPAIGN_ROOT/test"
bash integration/reproduce_simulation_v2.sh freeze dynamic "$CAMPAIGN_ROOT/dynamic"
```

源码、模型和运行安装树在freeze后必须保持原字节。`--model-path`要求相邻同名`.report.json`且SHA匹配；历史代理模型不能通过此校验。正式243次包括D24、静态T192和动态E27；`full_rule`自动使用规则评分与full映射，其余T/E方法使用同一冻结MLP。nonlinear的gamma=2，其余初始gamma=1。参数的任何开发集调整都应在T之前完成并重新冻结。

## 分批执行、动态和汇总

```bash
bash integration/reproduce_simulation_v2.sh execute --campaign "$CAMPAIGN_ROOT/test" \
  --smoke-report "$CAMPAIGN_ROOT/smoke_mlp/result.json" --resume
bash integration/reproduce_simulation_v2.sh execute --campaign "$CAMPAIGN_ROOT/dynamic" \
  --smoke-report "$CAMPAIGN_ROOT/smoke_mlp/result.json" --resume
bash integration/reproduce_simulation_v2.sh summarize --campaign "$CAMPAIGN_ROOT/development"
bash integration/reproduce_simulation_v2.sh summarize --campaign "$CAMPAIGN_ROOT/test"
bash integration/reproduce_simulation_v2.sh summarize --campaign "$CAMPAIGN_ROOT/dynamic"
```

执行器逐运行保存request、stdout、execution封印、原始产物和SHA；完整记录通过校验后`--resume`复用，不重复计算。半成品目录会阻止继续执行，必须保留并说明中断原因后使用新活动目录/协议版本；不要删除失败后重跑直到成功。新目录可先用`plan`生成逐项未运行表。

动态完整事件在`test_ring`的正常条件启动：相对任务开始8秒插入障碍或测量退化，28秒移除/恢复。raw/output传感器、物理实体及障碍传感处理链路实际参与后才算证据。保存`dynamic_events.jsonl`、`dynamic_config.json`、`dynamic_summary.json`、`sensor_pairs.jsonl`、commands、plans、truth和bag。完全封路后的统一恢复策略见研究协议，不使用真值控制。

## 数据与图表口径

每个实际运行目录包含实际参数/策略计数、来源哈希、TF发布者、Gazebo种子、编码器来源、quality_pairs、误差、质量统计覆盖、未知转移和fallback。所有时间是ROS源时钟；静态world↔map变换固定，误差配对50ms，不按轨迹拟合对齐。

汇总输出逐运行表、失败/无效/未执行分母、成功子集及全部有效评价、同地图/种子/条件配对差值。Q与当前/未来1秒误差按地图和条件分组，保留10箱；`per_run`和`run_macro`以完整运行等权，pooled字段只作描述。图中不把帧当独立试验。相机仅作质量输入，必须保留视觉退化但AMCL准确的反例。

本轮`historical_summary/`只重绘原有单次smoke的已保存汇总，不是新实验，无法由缺失的原始轨迹重新计算。正式运行未完成前不存在新收益比较、动态演示或训练验收。
