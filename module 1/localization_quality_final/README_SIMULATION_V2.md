# 新独立仿真版本的位置

本目录保留历史模块一成果。历史27条原始bag与部分源码未能在当前项目及合理的本地归档中找回，不能把保存的代理指标当作已重新计算。

可独立构建的完整模块一副本位于 `../../module 2/module_two/ros2_ws/src/localization_quality/`。新数据为实际Gazebo传感器、编码器和AMCL生成，D24按运行划分16训练/8验证；新模型为AMCL导航质量标量MLP，不输出多模态融合位姿。主实验及额外覆盖数据、模型与原始记录均在模块二的 `results/simulation_v2_execution_20261031/`，与历史数据分别保存。

验收和复现说明见模块二 `docs/simulation_v2_acceptance.md` 与 `docs/simulation_v2_reproduction.md`。
