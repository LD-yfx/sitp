# Git 版本管理范围

仓库保存源码、配置、模型、训练行、实验请求、清单、冻结快照、逐次结果、最终分析、视频、恢复脚本与校验清单。完整原始记录和中间报告保存在[本机归档](history.md)。只有 Git 仓库时仍可构建和重跑实验。复算历史数据还需要原始压缩包。

`ros2_ws/build`、`ros2_ws/install`、`ros2_ws/log`、`runtime`、`local_artifacts`、`local_runs`、`archives` 和 `archive/restored` 是本地产物。不要提交密钥、口令或本机环境文件。新实验使用独立的空目录。研究报告和历史哈希保留原字节。

[复现文档](simulation_v2_reproduction.md)介绍依赖安装、数据重采与快照恢复。发布时建议使用 `scripts/package_simulation_v2.py` 并指定新的 `--output` 和 `--evidence-root`。需要运行树时可加 `--native-install ros2_ws/install --runtime-scope full`。普通交付包只包含实际文件，不包含兼容链接或原始历史压缩包。
