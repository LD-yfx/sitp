# 独立全仿真 v2 复现

在 `module_two` 目录执行。先设置 `PROJECT_ROOT="$(cd ../.. && pwd)"`；所有新工作区与输出均放在项目根目录内。实际执行证据位于 `results/simulation_v2_execution_20261031/`，正式结论见 [验收记录](simulation_v2_acceptance.md)。源码和依赖均在当前工作区；不需要真实机器人、真实 bag 或外层 `module_one_reference`。历史代理模型与新 AMCL 质量模型分别保留。

## 环境、干净构建与测试

实际环境为 Ubuntu 22.04、ROS2 Humble、Gazebo Classic 11.10.2、Nav2/AMCL 1.1.20；完整依赖版本保存在结果目录的 `dependencies.lock.json`。需要可用的本机 DDS 通信和 Gazebo 相机渲染环境。本机使用已有图形环境，无显示环境可配置 Xvfb/Mesa。

```bash
sudo apt-get install python3-colcon-common-extensions python3-pytest python3-numpy \
  python3-scipy python3-matplotlib python3-opencv rsync xvfb \
  ros-humble-navigation2 ros-humble-nav2-bringup ros-humble-gazebo-ros-pkgs \
  ros-humble-xacro ros-humble-cv-bridge ros-humble-rosbag2 \
  ros-humble-rosbag2-compression-zstd ros-humble-tf2-geometry-msgs
export SITP_RESEARCH_WS="$PROJECT_ROOT/runtime/clean_repro/ros2_ws"
export SITP_SIM_RESULTS="$PROJECT_ROOT/local_runs/clean_repro"
export SITP_BUILD_JOBS=2
bash integration/reproduce_simulation_v2.sh preflight
bash integration/reproduce_simulation_v2.sh build
source /opt/ros/humble/setup.bash
source "$SITP_RESEARCH_WS/install/setup.bash"
cd "$SITP_RESEARCH_WS"
colcon test --executor sequential --event-handlers console_direct+
colcon test-result --verbose
```

回到 `module_two` 运行 `bash integration/reproduce_simulation_v2.sh test`。构建固定系统 Python 和系统 fmt/yaml，避免 Conda 解释器/链接库污染。机器人参考文件从包内及 ament 定位。构建目录可自选，工作区末级目录使用 `ros2_ws`，以供记录器定位源文件并审计安装版本。可选历史27张质量图测试因原始归档缺失仍会显示 skip；新运行的地图加载和原始指标复算另有实际证据，不依赖该归档。

## 从采集到汇总的入口

```bash
/usr/bin/python3 integration/reproduce_complete_simulation.py \
  --workspace "$PROJECT_ROOT/runtime/reproduce/ros2_ws" \
  --output "$PROJECT_ROOT/local_runs/reproduce" --plan-only
/usr/bin/python3 integration/reproduce_complete_simulation.py \
  --workspace "$PROJECT_ROOT/runtime/reproduce/ros2_ws" \
  --output "$PROJECT_ROOT/local_runs/reproduce" --workers 2
# 中断后复用封印完整的运行：同一命令增加 --resume
```

入口依次执行预检、干净构建、测试、规则 smoke、D24、训练、MLP smoke、冻结并执行 T192/E27、启动故障的单次原参数重试、6次补充开发机制试验、72次走廊实际退化覆盖补充测试及分开汇总。主矩阵243次，覆盖补充72次；6次机制试验另列。每阶段命令、日志和当前状态保存在 `pipeline_logs/` 与 `pipeline_state.json`。首次失败与启动重试结果分别报告。已有无效结果不能通过 `--resume` 覆盖。

D24 的地图为 dev_asymmetric/dev_rooms，四条件、种子0/1/2。种子0/1共16运行训练，种子2共8运行验证。必须具有完整的原始 bag、CSV、误差配对和架构记录。训练器拒绝将测试地图作为训练数据。算法失败但记录完整的开发运行保留，不因导航失败删掉。模型按完整运行等权训练，优化迭代数固定，模型、训练报告、训练行和配置一起冻结。

主静态矩阵为两张独立测试地图×三种子×四条件×八方法；动态为三事件×三种子×三方法。额外72次覆盖测试使用 test_corridors、新种子103—105、视觉/激光/联合三条件、八方法，只把原来未被路线经过的退化区扩展为整图，扰动强度保持不变；模型、导航和代价参数保持冻结。该补充单列，原矩阵的零曝光结果保留。

`full_rule` 使用规则融合和 full 映射；其余正式方法使用同一冻结 `amcl_mlp`。几何方法实际关闭质量代价层；nonlinear 的 gamma=2，其余 gamma=1。正式模型报告要求相邻的同名 `.report.json` 并验证 SHA。相机是质量输入，AMCL 位姿只融合激光、地图和编码器信息；本系统不是视觉/激光融合定位器。

## 复用本轮冻结模型和单次闭环

```bash
export SITP_CALIBRATED_MODEL="$PWD/results/simulation_v2_execution_20261031/model_v1/amcl_quality.yaml"
bash integration/reproduce_simulation_v2.sh run \
  --map-id dev_asymmetric --condition laser --method full \
  --fusion amcl_mlp --model-path "$SITP_CALIBRATED_MODEL" \
  --phase smoke --seed 0 --output "$PROJECT_ROOT/local_runs/new_smoke"
```

`result.json` 的 `valid_evidence`、`pose_metrics_valid` 和 `success` 分别表示证据、定位评价与导航成功。进程返回0只说明记录有效，不能替代成功判定。每次输出目录必须为空。当前旧活动的输入树可能已被后续开发更新，不应对它直接重新冻结或覆盖旧运行；从快照恢复可得到对应实际版本。

## 恢复原版本及重新运行

```bash
/usr/bin/python3 integration/restore_frozen_campaign.py \
  --campaign "$PWD/results/simulation_v2_execution_20261031/test_v1" \
  --run-id test__test_ring__normal__s100__full \
  --output "$PROJECT_ROOT/runtime/restored_cohort"
bash "$PROJECT_ROOT/runtime/restored_cohort/run_one.sh"
```

恢复器先检查五个归档及每个文件的 SHA，再恢复源文件、运行安装树、模型、地图和协议，生成独立输出的新运行命令。本轮已在新位置实际恢复并完成完整模型往返，证据见 `restoration_verified.json`、`restored_closed_loop_probe/`。默认新运行使用域90/端口11590；并行时自行分配无冲突值。原 Nav2 AMCL 未暴露随机种子，新的随机滤波运行不保证逐帧相同；离线重算保存的原始记录则应一致。

## 单独运行和恢复长矩阵

```bash
bash integration/reproduce_simulation_v2.sh freeze calibration "$PROJECT_ROOT/local_runs/new_D" --workers 2
bash integration/reproduce_simulation_v2.sh execute --campaign "$PROJECT_ROOT/local_runs/new_D" \
  --smoke-report "$PROJECT_ROOT/local_runs/new_smoke/result.json" --resume
/usr/bin/python3 integration/research_progress.py "$PROJECT_ROOT/local_runs/new_D"
```

正式 T/E 必须先校准并设置 `SITP_CALIBRATED_MODEL`。freeze 保存原字节归档和 SHA，execute 校验后按固定顺序分配两个隔离的 Gazebo/DDS 实例。完整运行被封印后可续跑，半成品必须保留、记录中断原因并按新版本处理。`retry_startup_failures.py` 仅允许启动超时、尚无导航动作且生命周期未激活 bt_navigator 的基础设施故障重启一次；导航失败、碰撞或任务超时不在该策略范围。

## 动态与原始数据

正式 E 在源时钟 epoch+8秒生成物理障碍或扰动真实测量，+28秒删除/恢复。障碍服务按 pause_physics→Spawn/Delete→unpause_physics 执行，保留请求/响应源时间及墙钟耗时；0.5秒源时间迟到门限保持不变。暂停的墙钟时间不能计入停止持续时间。传感器事件不暂停时钟，以原始/处理后同时间戳载荷哈希证明确实退化及恢复。

补充开发试验固定在 dev_asymmetric：下路障碍8—28秒；全封路8—70秒。统一在首次导航提前失败时等到固定释放时刻，再发同一目标一次。该恢复策略对全部方法相同，不读真值、质量或实际位姿来决定释放。

每个实际运行保留 bag、truth/estimates/encoder、commands/plans、传感器载荷配对、模块一CSV、窗口统计图、TF发布者、图连接、实际参数、模型SHA和策略计数。真值仅用于传感器物理环境和离线评价。误差按固定 world↔map 变换、50ms源时钟配对计算，不拟合轨迹对齐。字段定义见结果目录 `data_dictionary.md`。

## 离线复算与演示

在已 source 工作区的终端使用独立的新输出路径：

```bash
/usr/bin/python3 experiments/recompute_independent_metrics.py \
  --data-root results/simulation_v2_execution_20261031/test_v1 \
  --output "$PROJECT_ROOT/local_runs/recomputed_metrics.json"
/usr/bin/python3 experiments/analyze_independent_campaigns.py \
  --campaign results/simulation_v2_execution_20261031/test_v1 \
  --output "$PROJECT_ROOT/local_runs/static_first_attempt_report"
/usr/bin/python3 experiments/render_independent_replay.py \
  --trial results/simulation_v2_execution_20261031/development_event_probes/development__full_block__full \
  --output "$PROJECT_ROOT/local_runs/full_block_replay"
```

相关、分箱、置信区间和配对统计以完整运行为单位。逐帧合并图只作描述。报告同时给出成功子集与全部有效记录；不能把失败任务较短的路径/用时解释为效率收益。演示视频来自实际 bag 相机与保存的轨迹，不是新一次实验。结果目录 `demos/` 中已有可播放 MP4。


## 2026-11-02 文件集中整理

当前默认工作区为项目根目录 `runtime/ros2_ws`。原先 `/home/ld/sitp_simulation_v2*` 工作区、依赖下载记录和交付包均已移入 `local_artifacts/`，旧路径与新路径映射见项目根目录 `relocation_paths.json`。历史运行、冻结manifest及交付包保留原字节，其中绝对路径是当时的溯源记录，不能批量替换以免破坏SHA封印。旧CMake构建缓存也保留为历史副本；在新位置运行使用重新构建的默认工作区或快照恢复器。

旧交付包现在位于 `local_artifacts/sitp_simulation_v2/delivery_independent_20261101/`，可在该目录执行 `sha256sum -c SHA256SUMS`。项目文件集中后，新打包入口允许输出到项目内的 `archives/`，并排除历史归档集合、生成工作区和正在写出的归档目录，防止递归打包。
