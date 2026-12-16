# 历史归档和恢复

本机的 `archive/before-refactor-20261216.tar.zst` 约 4.03 GiB，含重构前的项目文件、两个模块、完整实验目录和当时的 ROS 安装树，共 20,199 个文件。Git 历史仍在原仓库。文件链接在快照中保存为普通文件，原本就缺失的 27 张历史参考地图不在快照内。

压缩包由本机保留，默认不会随 Git、源码 ZIP 或常规交付包分发。迁移设备前请单独保存压缩包、对应的 `.tar.zst.sha256` 和 `.files.sha256.gz`。压缩包和当前工作区在同一磁盘上。

## 检查和解压

从仓库根目录使用 GNU tar、zstd、gzip 和 sha256sum。仅校验压缩包时执行第一条命令。完整恢复会校验压缩包和解压后的每个文件，需约 8 GiB 可用空间。

```bash
bash scripts/restore_history.sh --check
bash scripts/restore_history.sh
```

默认恢复到 `archive/restored/`。脚本拒绝写入已有目录。也可将新的目标目录作为唯一参数传入。恢复出的源码和安装树仅供追溯，重建历史实验版本请用 [冻结快照恢复器](simulation_v2_reproduction.md)。

完整数据在 `archive/restored/module 2/module_two/results/simulation_v2_execution_20261031/`。此处保留失败尝试、重试、早期矩阵和中间报告。取用旧记录时保留文件原字节和源时间边界。

## 旧路径

```bash
python3 scripts/resolve_project_path.py /home/ld/sitp_simulation_v2_restored_test/new_run/result.json
```

解析器优先返回当前工作区中仍存在的文件，再查找默认恢复目录。原始数据分析应显式传入恢复目录，避免读取只保留报告和清单的工作目录。

## 复核 315 条记录

在已构建的仓库根目录运行。以下命令从原始位姿重新计算位置和航向的 RMSE、P95，再按原始矩阵逐项核对。首次失败和启动重试各自保留，汇总按矩阵选择。

```bash
source ros2_ws/install/setup.bash
RESTORED="$PWD/archive/restored"
R=results/simulation_v2_execution_20261031
RAW="$RESTORED/module 2/module_two/$R"
mkdir -p local_runs
OUT="$(mktemp -d "$PWD/local_runs/metrics.XXXXXXXX")"
reports=()
for group in development_v2 test_v1 dynamic_v2 exposure_supplement_v2 \
             test_startup_retries_v1 test_startup_retries_v2 \
             dynamic_startup_retries_v1 exposure_startup_retries_v1
do
  /usr/bin/python3 experiments/recompute_independent_metrics.py \
    --data-root "$RAW/$group" --output "$OUT/$group.json"
  reports+=(--report "$OUT/$group.json")
done
/usr/bin/python3 scripts/verify_selected_metrics.py \
  --restored-root "$RESTORED" --index "$R/delivery_index/experiment_matrix_315.csv" \
  "${reports[@]}" --output "$OUT/check.json"
```
