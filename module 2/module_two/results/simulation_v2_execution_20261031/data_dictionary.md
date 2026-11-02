# 独立仿真数据 v2

本目录全部传感器/位姿数据来自Gazebo和实际AMCL/Nav2运行，无真实机器人数据。development_v2含24个开发运行：种子0/1共16条训练、种子2共8条验证。test_v1是2张未参与拟合的地图×3个测试种子×4条件×8方法=192；dynamic_v1为27条事件序列。联调smoke、development_v1启动失败、追加开发演示及显式基础设施重试分开保存。

每个run的artifacts内：

- manifest.json：初始条件、坐标静态变换、实际代码/模型/场景哈希、模型/定位器/策略、冻结参数与任务时限。
- bag/：真实Gazebo原始相机/激光、退化后测量、编码器、AMCL/TF、独立真值、质量统计、控制/规划/事件。存储接收时间可为墙钟；离线评价使用各消息源时间及JSONL中的ROS源时钟，不能直接混用bag接收时间。
- truth.jsonl：world系Gazebo真实刚体位姿，仅评价；estimates.jsonl：map系AMCL+编码器TF估计；encoder.jsonl：odom系关节编码器积分。三者t均为源秒。
- module_one.csv：timestamp、估计位姿x/y/map坐标；q_laser/q_visual为平滑的模态质量，q_fused为实际所选评分器输出；q_laser_raw为融合前分数，已包含可用的AMCL协方差因子；q_visual_raw来自实际图像特征。strategy记录每帧实际策略。amcl_mlp的w_laser=1/w_visual=0表示AMCL输入模态，不能作为网络归因或融合位姿权重。启动前无法关联位姿的行保留nan和unavailable。
- quality_stats.jsonl：实际稀疏统计图，indices、mean、variance、sample_count及last_observed；未知格没有伪造观测。source/receipt时间均保留。在线窗口10源秒、容量256。
- quality_pairs.jsonl / error_rows.jsonl：固定world↔map变换下，50ms门限的真值配对；未来1秒误差只在离线计算，未进入在线模型。
- commands/plans/events/diagnostics/tf_audit.jsonl：源时间运动命令、实际Nav2路径、动作结果、处理状态和真实DDS TF发布者。
- dynamic_events.jsonl、dynamic_config.json、dynamic_summary.json、sensor_pairs.jsonl：Gazebo服务请求/响应时间包络、事件状态、物理扫掠碰撞/停车恢复及同源时刻的原始/处理后测量哈希。事件通知不能替代传感器改变证据。
- result.json：成功/失败/证据有效性分别记录，RMSE/P95、缺失率、碰撞、实际路径长度/任务源时间及墙钟时间、实际模型/插件参数、每帧策略计数、传感器退化计数、覆盖率和回退状态。

每个campaign的request/execution.json及sidecar封印用于断点校验，任何失败都保留。统计单位是完整运行；成功子集与全部有效运行分开，首次尝试与允许的基础设施重试分开。名义条件和实际退化帧数分别报告；路线未进入退化区时不能声称已受到相应传感器干扰。

quality_maps是从实际模块一CSV及估计位姿导出的离线累计图，与在线10秒窗口不同，不反馈给导航，也不作为预采先验。历史27条代理标签数据没有被混入本数据版本。


## 精确任务时间边界和本轮数据版本

新runner保存mission_interval.json及result.mission_interval，边界来自在线记录器状态，先于离线评价确定。旧动态记录以dynamic_summary.mission_interval保存准确边界；首个目标在事件服务启动之后，不能用它代替整个任务起点。recorded_interval.py对区间与mission_seconds一致性做硬检查。static旧记录可按第一目标与捕获持续时间恢复。初版动态复算的边界偏移诊断保留，修正后原误差逐项一致，没有时间/位姿拟合。

primary_243包含D24/T192/E27，exposure_supplement_72为单独冻结的实际全图退化覆盖补充。各自完整运行统计与首次/启动重试结果分开保存。delivery_index/experiment_matrix_315.csv保留cohort和actual_attempt_run_id。selected_metric_verification_v2.json要求315个选定结果全部具备原始位姿复算通过记录。

all_selected_quality_maps.json索引315张累计地图，全部通过现有模块二加载器。它们取自真实模块一输出且不反馈控制；在线统计使用10秒窗口，不能将累计图覆盖率冒充运行时覆盖率。历史27张代理运行地图未找回，可选历史检查的skip与本轮315张地图验收无关。
