# 公开序列与实机包复核

[分析口径](protocol.md) · [M2DGR 官方数据](https://github.com/SJTU-ViSYS/M2DGR) · [KISS-ICP](https://github.com/PRBonn/kiss-icp)

工作目录为 SITP 仓库根目录。以下命令使用本机 Ubuntu、系统 Python 3.10、ROS 2 Humble、已构建的 localization_quality 和已有的相机工作区环境。无需接入小车或打开驱动。原始现场图像只在本机读取。原始公开数据、转换包和依赖放在 Git 忽略的 local_runs 中。

## 用已导出的结果快速复核

只需 Python、NumPy 和 SciPy。该命令从逐帧轨迹表独立重算各时间跨度的误差、样本数、RMSE 及三路 Spearman 系数，并核对自采包的汇总计数。

```bash
/usr/bin/python3 experiments/m2dgr/verify.py results/m2dgr_20261223
```

## 准备输入

```bash
export W="$PWD/local_runs/m2dgr_study"
export R="$PWD/local_runs/sensor_data/run_20261222_163436_450928240"
export OUT="$PWD/results/m2dgr_20261223"
mkdir -p "$W"
python3 -m pip install --target "$W/deps" --only-binary :all: --python-version 3.10 \
  --no-deps rosbags==0.10.11 kiss-icp==1.3.0
python3 -m pip install --target "$W/deps" --only-binary :all: --python-version 3.10 \
  pydantic==2.14.4 pydantic-settings==2.15.0 typing_extensions==4.16.0
~/camera_ws/evaluate_data.sh "$R"
(source ~/camera_ws/joint_env.bash && /usr/bin/python3 experiments/m2dgr/diagnose.py "$R" "$OUT")
PYTHONPATH="$W/deps" /usr/bin/python3 experiments/m2dgr/extract.py "$W" 8
```

系统 Python 还需 numpy、scipy、matplotlib、requests 和 lz4。extract.py 使用官方 README 的公开链接，核对三个真值文件与 Git LFS 摘要。按 ROS1 文件头、文件尾连接表及分块索引选择 /camera/color/image_raw/compressed 和 /velodyne_points。请求采用 HTTP Range，核对每次返回的范围、长度和源文件总大小。公开链接失效或文件大小变化时先复核上游版本。原始包合计约 49 GB，本研究仅留上述两路消息和参考文件，不含完整的多相机、事件及 IMU 话题。允许按块续传。需保证本机仍能访问发布方网站。

## 转换与评价

```bash
for seq in room_01 room_dark_01 hall_02
do
  experiments/m2dgr/process.sh "$W" "$seq" "$W/processed/$seq" || break
done
/usr/bin/python3 experiments/m2dgr/report.py "$W" "$R" "$OUT"
(cd experiments/m2dgr && /usr/bin/python3 -m unittest test_metrics)
```

如需边下载边处理，在出现三个序列的索引计数后，另开一个终端，设置同一 W，执行上面的循环并在 process.sh 参数末尾增加 `--wait`。转换器最多等待单个缺失分块 30 分钟。中断后重新运行 extract.py 可补齐缺少的分块。若转换过程中断，请将对应的未完成输出目录移至其他位置再重新转换。

每个 .bin 文件对应原始包中的一个索引块，记录格式为单字节话题标记、四字节小端长度和原始 ROS1 序列化消息。每条消息分别转换至 ROS 2 CDR，保留头时间戳，写入 SQLite 时同时用该时间作包时间。请勿用转换包推断原 ROS1 接收延迟。转换时逐块核对两路消息数。process.sh 在指定目录已有 conversion.json 时复用转换结果。如需变更估计器参数或试跑片段，请重新指定输出目录。评估器会覆盖同一目录内的 quality.csv。

质量评分由项目的原生评价器完成，KISS-ICP 只使用激光点云和逐点相对时间。参考位置到误差分析阶段才读取。未提供里程计，因此日志中的 missing_stream 也会累计缺少里程计的帧。是否有效按输出 CSV 的 laser_valid、visual_valid 及时间配对检查。原生评价器逐帧延时受机器负载影响，未作为质量预测变量。

diagnose.py 单独读取本机原始包的 ROS 2 诊断消息和相机、雷达消息头。用诊断发布时间减去评价器记录的端到端延迟估计对应点云时刻，在 5 毫秒内匹配，允许录制开始与结束时错开。录包端另按 SQLite 接收时刻限制图像可用性。诊断中的 image_received 表示进入视觉质量队列的数量。处理后的队列丢弃计数不覆盖 DDS 订阅队列或回调前的延迟。

报告生成时，转换包的数据库用于交叉检查匹配时间，导出的 summary.json 含话题计数、对齐参数、定位器配置和真值等文件摘要。报告正文为人工解读，新运行时请将 OUT 设为新路径，避免图表与历史正文混用。
