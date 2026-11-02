# Git 版本管理范围

仓库保存项目源码、构建与运行脚本、配置、ROS 消息接口、机器人和场景资源、训练模型、训练行、冻结输入快照，以及实验请求、清单、验收报告、指标、图表和演示材料。

`runtime/`、`local_artifacts/`、`local_runs/`、`archives/`、Python 环境与缓存、ROS 工作区的构建和安装产物由本机维护。仿真实验目录中的原始 rosbag、逐帧 JSONL、`module_one.csv` 和进程日志保留在本地，通过 `.gitignore` 排除。密码、Token、私钥及 `.env` 文件应始终留在 Git 之外。

从 GitHub 克隆后，按[仿真复现文档](<module 2/module_two/docs/simulation_v2_reproduction.md>)安装依赖、构建并生成新的实验数据。已有模型和冻结快照可用于恢复对应版本及重新运行；快照恢复所需的 campaign 清单和逐运行 `request.json` 一并保存。原始记录的离线指标复算、视频重新渲染和封印完整性检查需要本地完整实验数据，不能仅凭 GitHub 中的报告完成。报告及清单中的历史路径和哈希用于追溯，原字节保持不变。

检查跟踪范围可使用：

```bash
git status --short
git ls-files
git check-ignore -v --no-index -- '需要检查的文件路径'
```

新增资源应先确认其用途、代码引用和敏感信息，再选择纳入 Git 或保存在本地。需要分发完整研究数据时，应使用独立的数据归档，并保存来源及校验和。
