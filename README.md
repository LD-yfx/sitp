# 多模态定位质量感知导航

系统通过图像与激光估计定位质量，将质量地图转换为 Nav2 全局代价，并在 Gazebo 中评估 AMCL 的定位误差。315 个仿真条件中有 312 次导航成功。现有对照实验尚未证明质量代价能稳定降低定位误差。

[项目计划](docs/项目计划_多模态定位质量感知导航.docx) · [技术说明](docs/navigation.md) · [仿真验收](docs/simulation_v2_acceptance.md) · [复现实验](docs/simulation_v2_reproduction.md) · [演示视频](demos/index.html)

## 自动前方选路

[五阶段实现与复现](docs/automatic_guidance.md) · [实机验证操作单](docs/robot_validation.md) · [交互轨迹对照](results/guidance_20261216/routes.html) · [逐次测试](results/guidance_20261216/trials.csv) · [配对统计](results/guidance_20261216/summary.json)

两张新地图的 120 次有效往返均成功，未记录碰撞。完整融合和原在线模式在全部单程选择同一通道，平均位置 RMSE 分别为 78.23 和 78.09 毫米，尚未验证稳定收益。

使用 `--method full --forward-mode auto_live` 自动提取候选路，结合地图、实时传感器和 AMCL 预测前方风险。已有独立巡检时用 `--forward-mode auto --survey-path 文件路径`。原有默认模式保持不变。

## 实机数据与前方误差预测

[研究报告](results/m2dgr_20261223/README.md) · [相关系数表](results/m2dgr_20261223/correlation.csv) · [复现命令](experiments/m2dgr/README.md)

自采包离线配对有效率为 99.93%，录制时在线为 34.67%。在 M2DGR 三个序列上，当前融合评分与随后 2 秒激光里程计位移误差的相关方向不一致，尚不足以据此调整选路权重。

## 手工双通道开发版

[实现、实测结果与复现命令](docs/forward_navigation.md) · [逐次对照](results/forward_dev_20261216/trials.csv)

新增占据地图预测、独立往返巡检、实时质量融合和 Nav2 应用回执。构建后运行 `bash scripts/run_forward_experiment.sh`。原有实验默认行为保留。新结果仅适用于已验证的开发条件。

## 开发与运行

以下命令均从仓库根目录执行。环境为 Ubuntu 22.04 和 ROS 2 Humble，依赖见[安装与复现](docs/simulation_v2_reproduction.md)。

```bash
bash scripts/build_research_native.sh
bash scripts/reproduce_simulation_v2.sh test
bash scripts/run_research_native.sh benchmark_runner --help
```

直接使用 ROS 命令前先执行 `source ros2_ws/install/setup.bash`。通过 `SITP_RESEARCH_WS` 可指定独立的实验工作区，构建脚本会为它复制源码。

| 目录 | 内容 |
|---|---|
| [ros2_ws/src](ros2_ws/src/) | 七个 ROS 2 包。质量评估在 `localization_quality`，代价模型在 `quality_aware_navigation`，Nav2 插件在 `quality_nav2_layer` |
| [scripts](scripts/) | 构建、运行、管线检查、批量实验、打包与恢复 |
| [tests](tests/) | 项目回归测试。各包的单元测试在相应包内 |
| [experiments](experiments/) | 离线对照、统计分析、指标复算与回放 |
| [models/amcl_v1](models/amcl_v1/) | 正式 AMCL 质量模型、训练行、报告与冻结参数 |
| [results](results/) | [315 条逐次结果](results/simulation_v2_execution_20261031/delivery_index/experiment_matrix_315.csv)、[主实验报告](results/simulation_v2_execution_20261031/validated_primary_report/)、各实验快照及复现请求 |
| [demos](demos/) | 演示页面、三段视频及关键帧 |
| [docs](docs/) | 项目计划、技术协议、验证与复现说明 |
| [archive](archive/) | 模块一旧版资料和本机历史归档。恢复方法见[归档说明](docs/history.md) |

## 新实验和历史数据

将新实验写入 `local_runs/` 下的新目录。原始 rosbag、逐帧记录、调试运行和中间分析已压缩归档。日常构建、演示、读取最终指标、恢复冻结版本均无需解压。复算历史指标或重绘视频前，先按[归档说明](docs/history.md)恢复原始数据。

`navigation/`、`module 2/module_two/`、`module 1/` 和本机的 `runtime/ros2_ws/` 提供旧路径兼容。开发和 Git 操作请直接使用上表中的目录。发布范围见 [Git 版本管理说明](docs/Git版本管理说明.md)。
