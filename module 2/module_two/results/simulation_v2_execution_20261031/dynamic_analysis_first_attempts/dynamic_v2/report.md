# 独立定位研究实验汇总

**这是 AMCL/实际配置定位器下的导航评估；多模态质量评分不等于多模态融合定位。相关性不证明因果。**

计划 27 次；执行 27 次；未执行 0 次；证据无效 1 次；有效试验中定位评价不完整 0 次；合格成功 26 次。

| 地图 | 条件 / 动态场景 | 方法 | 已执行/计划 | 无效 | 合格成功/已执行 | 定位覆盖合格RMSE均值 m | 成功子集RMSE均值 m |
|---|---|---|---:|---:|---:|---:|---:|
| test_ring | normal / full_block | full | 3/3 | 0 | 3/3 | 0.0820 | 0.0820 |
| test_ring | normal / partial_block | full | 3/3 | 0 | 3/3 | 0.0877 | 0.0877 |
| test_ring | normal / sensor_recovery | full | 3/3 | 0 | 3/3 | 0.0864 | 0.0864 |
| test_ring | normal / full_block | geometric | 3/3 | 1 | 2/3 | 0.0908 | 0.0908 |
| test_ring | normal / partial_block | geometric | 3/3 | 0 | 3/3 | 0.0903 | 0.0903 |
| test_ring | normal / sensor_recovery | geometric | 3/3 | 0 | 3/3 | 0.0803 | 0.0803 |
| test_ring | normal / full_block | linear | 3/3 | 0 | 3/3 | 0.0866 | 0.0866 |
| test_ring | normal / partial_block | linear | 3/3 | 0 | 3/3 | 0.0901 | 0.0901 |
| test_ring | normal / sensor_recovery | linear | 3/3 | 0 | 3/3 | 0.0834 | 0.0834 |

成功子集指标具有条件性。全部失败/无效运行仍在分母和 runs.csv 中；summary.json 另保留全部可观测片段、有效评价和成功子集三种口径。

## 配对比较

差值方向固定为 full 减对照。误差/长度/时间差为负表示该指标较低，但较短失败路线不能被解释成收益。

| 场景 | 对照 | 已执行配对/计划 | 含无效证据配对 | 合格成功率差 | 95%区间 |
|---|---|---:|---:|---:|---|
| full_block | geometric | 3/3 | 1 | 0.3333 | [0.0, 1.0] |
| full_block | linear | 3/3 | 0 | 0.0000 | [0.0, 0.0] |
| partial_block | geometric | 3/3 | 0 | 0.0000 | [0.0, 0.0] |
| partial_block | linear | 3/3 | 0 | 0.0000 | [0.0, 0.0] |
| sensor_recovery | geometric | 3/3 | 0 | 0.0000 | [0.0, 0.0] |
| sensor_recovery | linear | 3/3 | 0 | 0.0000 | [0.0, 0.0] |

连续指标配对结果和逐对标识见 summary.json。重采样单位是完整运行；去程与回程不作两个独立样本。质量关系按地图、条件、方法分组，十个质量区间保留空格与低样本标记。

散点图在筛选质量值或误差之前，固定每 10 行取 1 行；各图注明实际显示比例。相关系数与十箱统计始终使用全量数据，抽样仅用于显示。动态三种场景分别配对汇总。

## 失败与证据无效运行

- dynamic__test_ring__full_block__s100__geometric: finite positive mission interval, goal and fixed frame transform required; dynamic_sequence_missing_or_invalid; independent_truth_coverage_insufficient; infrastructure_exception; measurement_bridge_diagnostics_do_not_cover_mission; measurement_bridge_unplanned_passthrough_or_missing_diagnostics; no_complete_mission_interval; unexpected_estimates_coordinate_frame; calibrated_mlp_never_participated; no_actual_module_one_quality_during_mission

## 解释范围

- AMCL measures laser localization navigation; multimodal quality scoring is not multimodal fused localization.
- Quality correlations are observational, not evidence of causation.
- Paired bootstrap resamples complete runs, not frames or mission legs.
- Few maps and seeds limit generalization; intervals do not establish broad significance.
- All planned/executed/invalid denominators are retained. Successful-only metrics are conditional.
- All-observed metrics may cover failed runs only before termination and must not be treated as mission-wide accuracy.
- mission_seconds uses the simulation source clock; wall_seconds reports compute-time performance separately.
