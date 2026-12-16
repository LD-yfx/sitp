# 定位质量地图如何指导前方选路

2026-12-16 · 开发版 · ROS 2 Humble、Gazebo、Nav2、AMCL

本版可以在车辆还未驶入分支时，根据占据地图估计各处的激光定位风险。已有独立巡检时，叠加分方向的历史统计。机器人经过后，由模块一的实时图像和激光评分修正当地风险。跨通道决策还需要指定两条候选通道各自的比较段。导航器仍然向 NavFn 发送原终点。

[逐次实验结果](../results/forward_dev_20261216/trials.csv) · [最终带包运行的结果](../results/forward_dev_20261216/result.json) · [目标发送前的两次插件回执](../results/forward_dev_20261216/forecast_ready.jsonl)

## 运行

在仓库根目录运行。沿用 [安装说明](simulation_v2_reproduction.md)，保留原有 online 默认值和冻结的 v2 实验。新实验使用独立的 smoke 入口。

```bash
bash scripts/build_research_native.sh
bash scripts/run_forward_experiment.sh
```

脚本在 local_runs 下新建目录。先以几何规划分别经南北路点各往返 3 次，采集种子 41–43，再用种子 71–73 做六种自由选路对照。实际选路时只发终点，返程只发起点。脚本默认保留逐帧记录和结果，设置 RECORD_BAGS=1 可同时录包。可设置 FORWARD_DOMAIN、FORWARD_PORT。启动超时且未下发目标时允许一次重试，原记录也进入 CSV。已发目标的失败不重试。

仅体验一次无历史的前瞻规划可用以下命令。默认会生成 rosbag。

```bash
out="$(mktemp -d "$PWD/local_runs/map-only.XXXXXXXX")"
bash scripts/run_research_native.sh benchmark_runner \
  --map-id dev_asymmetric --method full --forward-mode map \
  --fusion amcl_mlp --model-path "$PWD/models/amcl_v1/amcl_quality.yaml" \
  --seed 91 --output "$out"
```

使用本轮[已采先验](../results/forward_dev_20261216/survey.json)时，将上面的 map 模式改为 fused，并增加下列参数。每次使用新的输出目录。先验有效期为构建起 30 天，过期后用完整脚本重采，勿修改时间戳。去掉 survey-path 仍可使用地图与实时融合。

```bash
--survey-path "$PWD/results/forward_dev_20261216/survey.json"
```

| 参数 | 作用 |
|---|---|
| --method geometric | 完全关闭质量插件 |
| --method full --forward-mode online | 保留原 10 秒完整统计快照 |
| --method full --forward-mode constant | 固定 140，检验统一加价 |
| --method full --forward-mode map | 只用占据图预测与通道比较 |
| --method full --forward-mode history | 只用独立巡检，必须提供先验 |
| --method full --forward-mode fused | 地图预测、可选历史、实时质量与新鲜 AMCL 协方差 |
| --passage-gain 0 | 关闭通道额外加价，保留格点代价和证据检查 |

前瞻模式也允许 --method linear，对有观测的格子使用线性映射。--method full 的历史和实时评分使用原有保守映射。地图预测在两种映射下相同。本版没有重新训练 MLP。AMCL 仍以激光、地图及编码器定位，视觉通过上游质量评分参与。

## 数据与实现

1. [forecast.py](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/forecast.py) 在 /map 上按照 QualityGrid 的原点、旋转和分辨率定位格心。对已知自由位置发射 72 束 360° 虚拟激光，最大量程 20 米。逐格追踪至第一个非自由格，未知、越界及超量程均不提供约束。用命中栅格面的法线近似局部表面法线，构造平移与旋转信息矩阵。消去航向后取平移最小特征值 λ，令风险为 exp(−λ/0.16)。这是几何约束的经验指标，对重复但局部特征丰富的结构可能过于乐观。地图或网格几何变更会重算，首版适用于当前尺寸的静态室内地图。
2. [build_survey.py](../ros2_ws/src/quality_localization_benchmark/quality_localization_benchmark/build_survey.py) 只接收独立、成功、正常工况的几何往返采集。用 module_one.csv 的估计位置和有效 q_fused，按去返程、趟次与格子取中位数。构建器读取项目生成的二值 PGM 和地图元数据。时间边界取自任务记录，位置真值及评估误差均不写入先验。加载时检查运行 ID、重复记录、评分模型、有效期、栅格几何和实际占据内容摘要。
3. [survey.py](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/survey.py) 每趟最多扩展一层可通行四邻格。两趟以上才支持历史评分，计数单位为独立趟次。共同历史覆盖不足 70% 时整层历史退出，fused 仍可依赖地图。通过检查的历史与地图风险在重叠格等权平均。1 秒内的 AMCL 平面标准差组合会提高预测风险。格龄不超过 1 秒且至少 3 帧时实时风险覆盖该格，稀疏新数据只允许提高风险。
4. 两条独有段按归一化弧长各采 100 点，比较双方均有支持的区间。如果共同覆盖低于 70%、风险均值差低于 0.01，或无法在两端截面之间分开通道，健康状态下输出零软代价。否则在较差通道的可通行连通区域增加 min(0.5, 10 × 风险差)，总风险不超过 1。乘 200 取整后交给 Nav2。未知质量维持 140，健康弃权时全图为零。源超时沿用 2 秒、插件超时沿用 5 秒，保守下限 200。插件不改 253、254、255。上述参数是开发初值。
5. [ros_node.py](../ros2_ws/src/quality_aware_navigation/quality_aware_navigation/ros_node.py) 发布 navigation_cost 及同时间戳的 /localization_quality/navigation_cost/sources。来源位 1、2、4、8、16 分别表示地图预测、直接历史、含扩展的历史、实时和恒定对照。地图预测可与历史重叠。收到空的实时快照时保留合格先验。原始 QualityGrid 的 known 字段和 quality_coverage 不包含预测。
6. [QualityCostLayer](../ros2_ws/src/quality_nav2_layer/src/quality_cost_layer.cpp) 写完有效全图后，向 navigation_cost/applied 发布同源时间戳的主代价图。runner 切换 outbound 或 return，等到同方向、同时间戳、1 秒内的请求图、来源图和实际回执后才发目标。result.json 的 forecast.receipts 记录覆盖、叠加代价和饱和，forecast.routes 对照首次规划与真实轨迹穿过 x=0 的方向。最终版本还记录首次路径与发目标前来源图的长度交叠 pre_goal_support。回执能证明目标前应用过该图，后续刷新仍可能影响规划。
7. 通用节点配置在 [quality_cost.yaml](../ros2_ws/src/quality_aware_navigation/config/quality_cost.yaml)。branches_path 为 JSON 文件，内容为两个按同一方向排列的 map 坐标折线数组，例如 [[[-1,-2.5],[1,-2.5]],[[-1,2.5],[1,2.5]]]。不指定时 map 和无历史 fused 只提供栅格代价。使用历史时还需设置 survey_path、score_id、evaluation_id 和 direction。基准场景的比较段见 [forecast_evidence.py](../ros2_ws/src/quality_localization_benchmark/quality_localization_benchmark/forecast_evidence.py)。新地图需要登记候选段并按其几何调整过线统计。首版不自动提取任意路网的岔路。

## 开发图结果

dev_asymmetric 正常工况，每组 3 个往返任务。下表为每次完整任务指标的算术均值。有效比较共 18 次，均成功且无接触。种子控制 Gazebo 和传感器，原版 AMCL 粒子采样仍有随机性。

| 方法 | 去返程实际通道 | 位置 RMSE / mm | P95 / mm | 路程 / m | 用时 / s |
|---|---|---:|---:|---:|---:|
| geometric | 南、南 | 102.84 | 134.58 | 20.61 | 65.60 |
| constant | 南、南 | 103.84 | 134.89 | 20.57 | 68.70 |
| online | 南、南 | 97.81 | 127.77 | 20.69 | 65.45 |
| history | 南、南 | 96.68 | 124.84 | 20.60 | 67.83 |
| map | 北、北 | 72.21 | 123.13 | 20.82 | 70.69 |
| fused | 北、北 | 70.97 | 114.26 | 20.99 | 68.80 |

融合相对原在线模式的平均位置 RMSE 下降约 27.4%，路程增加约 0.30 米，用时增加约 3.35 秒。地图单独使用已经改变选路，两种新模式平均仅差约 1.24 毫米。独立视觉或历史增益、跨地图收益均未证实。history 去程因分差小而弃权，回程两路共同历史覆盖仅 50%，也弃权。

### 证据与失败记录

- CSV 保留 35 条尝试。六条 survey 为独立巡检。主比较筛选 dev_asymmetric、normal、种子 71–73 且 valid 为 True。dev_72_map 启动超时，按原条件再跑一次 retry_72_map。首次失败不参与均值。first 为只叠加格点时的开发探针，去程走南路。check 为加入通道加价后的同种子试跑，走北路。两者均不纳入主比较。
- dev_rooms 的 rooms_map 在几何回退时发生控制器无法取得进展，去程失败。原比较带超出隔墙宽度，两路被判为连通。将半宽从 0.5 米缩至隔墙半宽 0.2 米后，rooms_revised 在发目标前启动超时，retry_rooms_revised 完成往返，两路因分差小仍回退。保留原失败，不能据此断定控制器问题已解决。
- 激光退化补充 laser_fused 去程走北路，返程首条规划走北路但实际走南路。两个任务的实际退化帧数不同，单独报告，不并入正常组。
- final_fused 是最后版本的录包验证，种子 91，去返程均走北路，RMSE 77.57 毫米。去程首条路径 99.10% 使用地图预测，0.90% 使用实时数据。直接历史和扩展历史分别覆盖 28.24% 和 21.77%，与地图预测重叠。回程因历史覆盖不足，历史占比为零。
- 原始记录在本机 local_runs/lookahead.wWkII6Ik/，最终录包在其 final_fused/bag/。主比较未录包，有逐帧 JSONL 和 CSV。表中留空的首次路径来源比例表示采集时还未增加该字段。CSV 的 result_sha256 可与原始结果核对。
- 回归执行 bash scripts/run_package_tests.sh。Python 项目测试 149 项通过，缺历史参考数据跳过 1 项，导航报告 8 项通过，colcon 汇总 225 项通过。各统计范围有交叠，不相加。
