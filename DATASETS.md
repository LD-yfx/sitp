# 数据集获取与复核

本页对应 2026 年 12 月 23 日整理的数据，参考代码版本 `fc7b4e60`。原始数据与代码分开存放。只需复核公开序列的统计时，在仓库根目录安装 NumPy、SciPy 后运行以下命令，无需下载录包。

```bash
/usr/bin/python3 experiments/m2dgr/verify.py results/m2dgr_20261223
```

## 公开数据

[M2DGR 官方数据表](https://github.com/SJTU-ViSYS/M2DGR)提供 `room_01`、`room_dark_01`、`hall_02` 的 Rosbag、GT 及引用说明。优先按照[下载与提取步骤](experiments/m2dgr/README.md#准备输入)运行 [extract.py](experiments/m2dgr/extract.py)，脚本读取官方链接并提取相机、激光和参考轨迹。三个原包合计约 49 GB。公开数据由原作者分发，同济云盘包中不再复制。

[AMCL 训练行和模型](models/amcl_v1/)随 Git 提供。下表中的 27 组 Gazebo 录包用于模块一跨模态质量评估，两者的训练方法见[正式数据卡](ros2_ws/src/localization_quality/docs/5_data_card.md)及 [AMCL 模型报告](models/amcl_v1/amcl_quality.report.json)。

## 申请项目数据

请向[项目仓库](https://github.com/LD-yfx/sitp)维护者说明下表中的包名、复现实验和所需范围。若仓库已开放 Issues，可用它提出申请，联系邮箱、账号及分享凭据请私下交换。由维护者确认可提供的范围后单独发送同济云盘访问方式。当前页面未提供公开下载链接。

| 包名 | 下载量约 | 内容与适用范围 |
|---|---:|---|
| `formal_gazebo_27` | 374 MiB | 27 组训练、验证和测试录包，81 个原始文件及 27 个对应世界文件。[数据清单](archive/module_one/localization_quality_final/results/formal_training/formal_dataset_summary.json) |
| `benchmark_315` | 3.24 GiB | [实验矩阵](results/simulation_v2_execution_20261031/delivery_index/experiment_matrix_315.csv)选定的 315 条记录，含失败任务和被选中的重试，提供位姿、质量、控制与录包等文件。其他尝试请参阅[历史归档](docs/history.md) |
| `guidance_120` | 197 MiB | [自动选路](results/guidance_20261216/trials.csv)的 120 次正式往返、12 次独立巡检和 4 次额外尝试，含轨迹、诊断、决策及冻结先验 |
| `forward_dev_35` | 56 MiB | [手工双通道开发记录](results/forward_dev_20261216/trials.csv)的 35 行对应文件，含巡检、测试及重试 |
| `sensors_20261222` | 4.52 GiB | 约 150 秒的自采 ROS 2 录包、内参、配对索引、诊断统计及离线评分，含现场原始图像，需单独授权。无独立定位真值 |

2026 年 6 月的 [my_dataset](ros2_ws/src/localization_quality/config/dataset_description.md) 仅用于接口与时延测试，和 12 月录包分开管理。本批数据不包含该早期录包。项目授权范围以具体分享说明为准，转发含现场图像的材料前，请与提供者确认授权范围。

## 下载与校验

每次只下载一个包所在的完整子目录，保留 `SHA256SUMS`、`FILES.sha256` 及所有压缩文件。315 项定位基准分两卷，12 月真机数据分三卷，其他各为一个压缩文件。分卷从 `part000` 开始，不能单独解压。

在仓库根目录使用 Bash、GNU tar、zstd 和 sha256sum。将第一行改为已下载的单个包目录。下列命令在 Git 忽略的 `local_runs/` 中新建独立目录，先校验分卷，再解压并逐文件复核。

```bash
pkg="$HOME/Downloads/01_仿真训练"
mkdir -p local_runs
out="$(mktemp -d "$PWD/local_runs/data.XXXXXXXX")"
(
  set -eo pipefail
  cd "$pkg"
  pkg="$PWD"
  sha256sum --check SHA256SUMS
  cat -- *.tar.zst* | tar --zstd -xf - -C "$out"
  (cd "$out" && sha256sum --check "$pkg/FILES.sha256")
  printf '已校验目录 %s\n' "$out"
)
```

## 按实验复核

以下示例各自使用上一步对应包的 `$out`。请在同一终端的仓库根目录执行，输出文件使用新路径。

**27 组训练录包**　保留解压后的 `data/` 与 `simulation/` 相对位置。以下命令重建摘要并与 Git 中的参考文件比较。

```bash
/usr/bin/python3 ros2_ws/src/localization_quality/scripts/summarize_formal_dataset.py \
  "$out/data/formal_gazebo" "$out/summary.json"
cmp "$out/summary.json" archive/module_one/localization_quality_final/results/formal_training/formal_dataset_summary.json
```

**315 项定位基准**　先按[复现说明](docs/simulation_v2_reproduction.md)构建 ROS 2 工作区。解压后保留历史目录层级，验证脚本会将原始索引路径映射到新目录。

```bash
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
/usr/bin/python3 experiments/recompute_independent_metrics.py \
  --data-root "$out" --output "$out/recomputed.json"
/usr/bin/python3 scripts/verify_selected_metrics.py --restored-root "$out" \
  --index results/simulation_v2_execution_20261031/delivery_index/experiment_matrix_315.csv \
  --report "$out/recomputed.json" --output "$out/verified315.json"
```

**120 次自动选路**　下列复核只读历史记录。重新运行选路实验时，请按[自动选路说明](docs/automatic_guidance.md)重新采集过期先验。

```bash
/usr/bin/python3 scripts/analyze_guidance.py "$out" "$out/checked_routes"
cmp results/guidance_20261216/summary.json "$out/checked_routes/summary.json"
cmp results/guidance_20261216/trials.csv "$out/checked_routes/trials.csv"
```

**35 条开发记录**　[开发版逐次表](results/forward_dev_20261216/trials.csv)中的 `run_id` 对应解压目录下的同名子目录。其 `result.json` 摘要应与 `result_sha256` 一致。

**12 月真机录包**　将 [实机复核指南](experiments/m2dgr/README.md) 中的 `R` 指向 `$out/run_20261222_163436_450928240`。运行 `ros2 bag info "$R/bag"` 可检查消息数量。可用该包检查配对及处理延迟，不适合据此计算绝对定位误差。
