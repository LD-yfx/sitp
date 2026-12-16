# 自动提取候选路线与前方定位风险

这版将前方选路接到 ROS 2 全局代价层。已有的 online 和手工双通道模式保持可用。使用新模式需显式指定 `--forward-mode`。实验用的目标和已知地图由任务提供，机器人当前位姿取自独立定位链，真值只用于离线评分和仿真测量环境。

[逐次测试](../results/guidance_20261216/trials.csv) · [开发、动态及失败记录](../results/guidance_20261216/development.csv) · [统计汇总](../results/guidance_20261216/summary.json) · [冻结设计](../results/guidance_20261216/design.json)

## 2026 年 12 月 16 日仿真结果

**自动模式能在出发前影响规划器的选路。这次独立测试未证明完整融合比原在线模式更准确。** 完整融合与原在线模式在两张新地图上的 48 个单程都走同一条通道，平均位置 RMSE 相差 +0.14 毫米。保留原有默认配置，自动模式可单独启用。

[交互轨迹对照页](../results/guidance_20261216/routes.html)可下载后在浏览器离线打开。选择地图、工况、种子、方向和方法，分别查看首条规划与实际行驶轨迹。表中每一行取 24 次有效往返的任务均值。P95 是各次任务误差第 95 百分位的均值。

| 方法 | 成功往返 | 碰撞次数 | 位置 RMSE / mm | P95 / mm | 路程 / m | 用时 / s |
|---|---:|---:|---:|---:|---:|---:|
| geometric | 24/24 | 0 | 76.94 | 115.88 | 22.35 | 70.83 |
| online | 24/24 | 0 | 78.09 | 117.83 | 22.33 | 70.95 |
| auto_map | 24/24 | 0 | 80.09 | 118.83 | 23.34 | 75.39 |
| auto_live | 24/24 | 0 | 81.81 | 124.06 | 23.33 | 75.12 |
| auto | 24/24 | 0 | 78.23 | 117.88 | 22.35 | 72.65 |

三种自动模式共 144 个单程，发目标前均取得 Nav2 应用回执，推荐路线、首条规划和实际通道均一致。fork_equal 上所有方法均走北侧。fork_detour 上 auto_map 和 auto_live 均走南侧，auto、online 和 geometric 均走北侧。完整融合相对 auto_live 改变了 24 个单程，相对 online 改变了 0 个单程。

| 对照方法 | auto 减对照的 RMSE / mm | 分组 95% 区间 / mm | 双侧符号翻转 p |
|---|---:|---:|---:|
| geometric | +1.29 | [−1.65, +3.89] | 0.4375 |
| online | +0.14 | [−0.90, +1.37] | 0.7813 |
| auto_map | −1.86 | [−6.28, +2.11] | 0.5000 |
| auto_live | −3.58 | [−7.01, −0.99] | 0.0625 |

| 任务组 | geometric | online | auto_map | auto_live | auto |
|---|---:|---:|---:|---:|---:|
| 对称隔墙 | 75.10 | 77.67 | 75.73 | 79.34 | 78.36 |
| 南侧绕行 | 78.78 | 78.51 | 84.44 | 84.29 | 78.10 |
| 正常 | 76.14 | 79.69 | 78.36 | 80.80 | 80.92 |
| 激光退化 | 78.25 | 76.65 | 79.42 | 81.39 | 76.75 |
| 视觉退化 | 77.61 | 78.25 | 83.06 | 80.88 | 78.22 |
| 联合退化 | 75.75 | 77.77 | 79.51 | 84.19 | 77.03 |

上表为分组平均位置 RMSE，单位毫米。每个方法按地图分组各 12 次，按传感器条件分组各 6 次。完整融合在联合退化时比 online 低 0.74 毫米，正常工况高 1.23 毫米。历史先验改变了绕行地图的决策，但同一张图上每种方法在四种工况下都选择相同通道。前方尚无实测时，正常巡检和静态几何无法预知局部传感器退化。实际退化暴露还取决于所选路线，不能由该表推断单一传感器的独立收益。

完整融合在两张新图的 24 次任务中累计得到 6422 个可评估预测窗口。先计算各任务 MAE，再平均得到未来 1、2、3 秒的最大位置误差预测 MAE 分别为 25.45、25.58、25.68 毫米。滚动预测可运行，测试中未观察到仅由实时信息引起的换路。auto_map 记录到 4 帧过期回退。完整融合未触发历史冲突隔离，相关行为只由单元测试验证。

### 原开发地图与动态验证

[补充试验明细](../results/guidance_20261216/supplement.csv)按当前保留范围汇总了 6 次原开发地图往返和 3 次动态验证。原图结果是实验完成后选取的单地图案例，不能代表跨地图平均效果。

在原开发地图的正常工况下，两种方法分别用种子 121、122、123 完成 3 次往返。几何规划去返程均走南侧，平均位置 RMSE 为 98.82 毫米。无历史自动模式 auto_live 去返程均走北侧，平均位置 RMSE 为 72.37 毫米，降低 26.77%。该降幅只适用于这张开发地图和这组配置。

最终版本在 test_ring 上的局部封路、完全封路、传感器恢复各 1 次，均完成事件序列与往返，未记录碰撞。完全封路时发生一次障碍触发的候选路线切换。三次均未观察到因全部候选被排除而撤去偏好的分支，完全阻塞回退由合成测试覆盖。只验证了仿真事件下的行为，尚未进行实车测试。

### 复核与失败记录

- 主矩阵 120 个有效任务，另有 3 次发目标前启动超时。独立巡检 12 次有效，另有 1 次坐标变换审计未就绪。四次均按原配置重试成功。[逐次记录](../results/guidance_20261216/trials.csv)共 136 行。巡检期间修正了批处理对空任务区间的识别，核对地图和算法输入未变后再冻结对照实验。
- 固定路线开发采集有 1 次启动超时，重试后共 24 次有效。[开发记录](../results/guidance_20261216/development.csv)还包括冻结前的接入与动态试跑。
- 原始数据位于本机 `local_runs/stages_1797426711657/`。主矩阵在 matrix，补充试验在 supplement，另有一次 fork_detour 联合退化的单独录包验证在 bag_example，成功往返，位置 RMSE 为 75.14 毫米。录包验证不计入矩阵。两份冻结历史的有效期截至北京时间 2027 年 1 月 15 日约 21 时 23 分。
- 已核对 90 项冻结输入摘要。项目测试 157 项通过，缺少历史参考数据跳过 1 项。导航报告测试 8 项通过，colcon 汇总 225 项通过，统计范围有交叠。Firefox 检查了 144 种页面筛选组合与图层开关。

## 运行

在仓库根目录使用 Ubuntu 22.04、ROS 2 Humble 和系统 Python。算法另用 python3-scipy 与含 ximgproc 的 python3-opencv。先按[原环境说明](simulation_v2_reproduction.md)安装 ROS 和 Gazebo 依赖。每次独立实验使用空目录。

```bash
bash scripts/build_research_native.sh
bash scripts/run_research_native.sh benchmark_runner \
  --map-id fork_detour --condition combined --seed 111 --method full \
  --fusion amcl_mlp --model-path "$PWD/models/amcl_v1/amcl_quality.yaml" \
  --forward-mode auto \
  --survey-path "$PWD/results/guidance_20261216/fork_detour.json" \
  --output "$PWD/local_runs/guidance_example"
```

巡检有效期为生成后 30 天。过期后可用下面的矩阵命令重新采集，或使用 auto_live 并去掉 survey-path。完整模式在没有指定巡检文件时也可运行。已指定但校验失败的巡检文件会阻止该配置启动。

| 对照 | runner 参数 | 用于路线评分的信息 |
|---|---|---|
| geometric | `--method geometric` | Nav2 几何规划，质量插件关闭 |
| online | `--method full` | 原在线栅格代价 |
| auto_map | `--method full --forward-mode auto_map` | 地图虚拟扫描、候选路长度和不确定性传播 |
| auto_live | `--method full --forward-mode auto_live` | 加入实时激光、视觉、AMCL 和短时误差预测 |
| auto | `--method full --forward-mode auto --survey-path …` | 再加入方向性历史 |

### 1. 路网与岔路

[拓扑提取](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/topology.py)在按机器人半径膨胀过的已知自由区域细化骨架。端点经四邻域可达路径接入骨架，防止越墙吸附。压缩度为 2 的链，按路径长度枚举简单路径，用绕障签名去除同一通道的像素级重复，候选路径出现多个后继的位置即为岔路。默认最多 4 条，搜索预算为 4096 次队列弹出。单路、无法连接及预算用尽时不强行生成替代分支。截断标志见诊断消息。

基准程序仅向节点传入起终点。通用部署的 `branches_path` 可指向 `{"endpoints":[[-4.8,0],[4.8,0]]}`，坐标使用地图坐标系。返程设置 `direction=return`。也可在收到定位后向 `/goal_pose` 发布同坐标系的目标。普通 NavigateToPose 客户端需要同步提供目标。自动模式的路网不读取旧的 PROBES。离线程序另从 PGM 重建候选路，以轨迹各段长度加权计算其到各候选骨架的平均距离，最近两条差距不超过 0.1 米时保留为未判定。两张新地图中路线 0、1 分别经过北、南通道。ROS 消息中的分辨率为单精度，边界处的重建采样可能相差一格。

### 2. 路径传播与未来误差

[传播模型](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/uncertainty.py)沿每条候选路逐段更新标量位置方差。过程增量随距离、风险平方及连续弱段长度增长，低风险观测使方差指数衰减。风险达到 0.55 计入连续弱段。诊断报告峰值、平均值、末端值、最长弱段和峰后恢复距离，未达到恢复阈值记为 null。路线分数为长度、4 倍标准差沿程积分、6 倍峰值、0.25 倍最长弱段、3 倍末端值以及当前位姿至候选路连接距离的 2 倍之和。权重为工程设定。该标量用于排序，无权修改 AMCL 的协方差。

[训练工具](../ros2_ws/src/quality_localization_benchmark/quality_localization_benchmark/train_horizons.py)只用开发地图 dev_asymmetric 的几何定线往返。在两条路线、四种条件下以种子 91 和 92 的 16 次任务拟合岭回归，用种子 93 的 8 次任务独立验证。特征包含平移和航向离散度、线速度和转速绝对值、两路质量。标签为未来 1、2、3 秒内最大平移误差，截断窗口和时间缺口不参与拟合。在线缺少新鲜协方差或双路质量时停用该预测头。部署参数与每次采集的摘要在[模型文件](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/horizons.json)。

| 留出验证 MAE | 1 秒 | 2 秒 | 3 秒 |
|---|---:|---:|---:|
| 训练均值常数 | 29.28 mm | 29.18 mm | 29.05 mm |
| 短时模型 | 27.07 mm | 26.84 mm | 26.61 mm |

训练与验证分别有 4284、2145 个时间窗口。相邻窗口重叠，独立单位为任务。模型预测短时误差幅度，路线差异来自沿途风险和传播模型。重新采集、离线拟合可运行 `/usr/bin/python3 scripts/collect_guidance_development.py local_runs/guidance_training`。输出 candidate.json，已部署权重保持冻结。

### 3. 历史和实时融合

[巡检处理](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/survey.py)按任务和去返方向独立保存，先验来自正常工况下独立的几何往返。每趟每格取质量中位数。沿可通行四邻域最多扩展 0.6 米，按候选弧长每 0.5 米统计独立趟次均值与方差。至少 3 趟支持且逐趟留一的最大均值偏移不超过 0.08 才参与。扩展点权重再乘 0.6。已有实测累计至少 3 帧且与历史差异大于 0.25 时，隔离该段至本方向的路网重建。方向切换或地图重建后重新评价冲突。

跨任务更新使用 `ros2 run quality_localization_benchmark build_survey --world 地图目录 --append-to 原先验.json --output 新先验.json 新巡检目录`。只接受成功的正常几何巡检，按运行 ID 和 CSV 摘要去重，核对评分模型、地图、栅格和有效期。追加后采用两个版本中较早的到期日。执行中和本次测试数据不会自动写回已冻结先验。

[融合器](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/adaptive.py)按几何约束强弱、历史样本量和离散程度、实测格龄和方差分配权重。激光和视觉质量分别由 metrics 的有效标志控制，按接收时间和前方距离衰减，在 3 米内起作用。激光基础权重为 1，视觉为 0.45。当前 AMCL 离散度与短时预测提高风险敏感度。metrics 消息无源时间戳，时效按 ROS 接收时间判断，延迟传输仍会带来偏差。

### 4. 动态障碍和路线切换

[决策模块](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/guidance.py)读取 Nav2 已应用回执中值为 253–255 的栅格作为阻塞提示。质量软代价无法触发此判定。若当前路径受阻则立即排除，所有候选均受阻时撤去偏好，由 Nav2 实施避障和恢复。正常换路要求新路线分数低至少 5%、连续 3 次更新确认且距上次切换至少 2 秒。越过最后岔路后保持路线，遇到阻塞时仍可切换。只对竞争通道的独有区域施加上限 130 的软代价。全局规划仍由 Nav2 周期执行，局部控制和碰撞检查保持原配置。

位姿或已收到的主代价图过期会撤去路线偏好，质量统计本身过期沿用原保守代价。主代价图投影要求轴对齐，按质量格中心采样。静态骨架不会穷举所有临时绕行，Nav2 仍可寻找候选集合之外的可行路线。运行时检查 `/quality_navigation/diagnostics` 中的 candidates、selected、decision、future_max_m 和 master_fresh。首条规划前的请求、来源和插件回执按同一时间戳匹配，记录在 forecast_ready.jsonl。

### 5. 独立地图实验与复算

```bash
/usr/bin/python3 scripts/run_guidance_matrix.py local_runs/guidance_matrix --workers 4
/usr/bin/python3 scripts/analyze_guidance.py local_runs/guidance_matrix local_runs/guidance_report
/usr/bin/python3 scripts/guidance_view.py local_runs/guidance_matrix local_runs/guidance_report
/usr/bin/python3 scripts/run_guidance_supplement.py local_runs/guidance_supplement
/usr/bin/python3 scripts/analyze_guidance_supplement.py local_runs/guidance_supplement local_runs/guidance_report/supplement.csv
bash scripts/run_package_tests.sh
```

实验在独立于 v2 的 smoke 命名空间中运行。矩阵脚本按固定顺序生成任务，用固定随机数打乱执行顺序，每个并发进程独享 ROS 域和 Gazebo 端口。两张[独立地图](../ros2_ws/src/quality_localization_benchmark/quality_localization_benchmark/guidance_worlds.py)均未参与短时模型拟合。fork_equal 的主隔墙上下对称，北侧外墙有凸起，退化区在南侧。fork_detour 的南路绕行较远，北路有退化区。区域只在传感器仿真中生效，不进入导航算法。每图通过骨架自动选取两条采集通道，各用 101、102、103 三个种子采集正常工况的往返，冻结先验后再开始测试。含历史的方法属于已巡检新地图条件。无先验的 auto_live 单独列出。

测试覆盖每张地图的正常、激光退化、视觉退化和联合退化，以 111、112、113 三个种子分别运行五种方法，共 120 次往返。Gazebo 与传感器扰动使用指定种子，Humble 的 AMCL 不能由该参数固定随机状态。测试仅在发目标前发生基础设施故障时允许最多两次原条件重试，所有尝试进入 CSV。发生导航失败后不补跑。保留 JSONL、CSV、参数、地图与源代码摘要，批量测试关闭 rosbag。执行过程中请保持源码和安装版本一致。

统计以完整任务为单位。逐方法报告有效任务数、成功数和碰撞数，误差、路径长度和时间均值取有效且成功的往返。对照差值按地图、退化条件和种子匹配双方有效且成功的任务，方向为 auto 减对照。每个地图与种子的四个条件整组重采样，固定随机种子进行一万次 bootstrap，并枚举各组的符号翻转给出双侧描述性 p 值。仅有两张地图和六个分组，区间不能外推到一般环境，多重比较也未经校正。

`recommended_i` 从目标发出前已匹配回执对应的诊断帧提取，`first_plan_i` 和 `actual_i` 分别依据首条计划、行驶真值轨迹识别。i 为 0 表示去程，1 表示返程。未匹配字段留空。推荐不等于路线实际被改变，需与同条件基线比较。来源覆盖率记录首条规划与代价来源栅格的重叠，历史和实时来源仅在参与计算的骨架采样格标记，软代价对相邻通道区域的影响不能由覆盖率单独推断。

补充实验使用独立工作区，在原开发地图上对比正常工况下的几何规划与无历史自动模式，并在 test_ring 上运行注册的局部封路、完全封路和传感器退化恢复事件。补充数据不计入 120 次测试。动态事件各一次，反映功能验证，无法估计长期可靠性。
