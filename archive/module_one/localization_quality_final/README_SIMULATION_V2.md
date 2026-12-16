# 新独立仿真版本的位置

本目录保留历史模块一成果。上层的 `COLCON_IGNORE` 让 colcon 跳过这份不完整的旧包。与当前包字节相同的文档、模型、头文件和启动文件通过相对链接共享，编辑链接会改变开发目录的对应文件。历史版本可按 Git 提交 `6c967718` 查询。

历史27条原始bag与部分源码未能在当前项目及合理的本地归档中找回，不能把保存的代理指标当作已重新计算。

可独立构建的完整模块一副本位于 `../../../ros2_ws/src/localization_quality/`。新数据为实际Gazebo传感器、编码器和AMCL生成，D24按运行划分16训练/8验证；新模型为AMCL导航质量标量MLP，不输出多模态融合位姿。当前结果位于仓库根目录的 `results/simulation_v2_execution_20261031/`，正式模型见 `models/amcl_v1/`。原始记录恢复步骤见 `docs/history.md`。

验收和复现说明见模块二 `docs/simulation_v2_acceptance.md` 与 `docs/simulation_v2_reproduction.md`。
