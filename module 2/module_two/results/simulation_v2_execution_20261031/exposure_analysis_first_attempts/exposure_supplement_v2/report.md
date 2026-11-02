# 独立定位研究实验汇总

**这是 AMCL/实际配置定位器下的导航评估；多模态质量评分不等于多模态融合定位。相关性不证明因果。**

计划 72 次；执行 72 次；未执行 0 次；证据无效 2 次；有效试验中定位评价不完整 0 次；合格成功 70 次。

| 地图 | 条件 / 动态场景 | 方法 | 已执行/计划 | 无效 | 合格成功/已执行 | 定位覆盖合格RMSE均值 m | 成功子集RMSE均值 m |
|---|---|---|---:|---:|---:|---:|---:|
| test_corridors | combined | full | 3/3 | 0 | 3/3 | 0.1084 | 0.1084 |
| test_corridors | combined | full_rule | 3/3 | 0 | 3/3 | 0.1138 | 0.1138 |
| test_corridors | combined | geometric | 3/3 | 0 | 3/3 | 0.1074 | 0.1074 |
| test_corridors | combined | linear | 3/3 | 0 | 3/3 | 0.1157 | 0.1157 |
| test_corridors | combined | no_age | 3/3 | 0 | 3/3 | 0.1117 | 0.1117 |
| test_corridors | combined | no_count | 3/3 | 0 | 3/3 | 0.1144 | 0.1144 |
| test_corridors | combined | no_variance | 3/3 | 0 | 3/3 | 0.1115 | 0.1115 |
| test_corridors | combined | nonlinear | 3/3 | 0 | 3/3 | 0.1132 | 0.1132 |
| test_corridors | laser | full | 3/3 | 0 | 3/3 | 0.1150 | 0.1150 |
| test_corridors | laser | full_rule | 3/3 | 0 | 3/3 | 0.1122 | 0.1122 |
| test_corridors | laser | geometric | 3/3 | 0 | 3/3 | 0.1125 | 0.1125 |
| test_corridors | laser | linear | 3/3 | 0 | 3/3 | 0.1152 | 0.1152 |
| test_corridors | laser | no_age | 3/3 | 0 | 3/3 | 0.1147 | 0.1147 |
| test_corridors | laser | no_count | 3/3 | 1 | 2/3 | 0.1170 | 0.1170 |
| test_corridors | laser | no_variance | 3/3 | 1 | 2/3 | 0.1102 | 0.1102 |
| test_corridors | laser | nonlinear | 3/3 | 0 | 3/3 | 0.1098 | 0.1098 |
| test_corridors | visual | full | 3/3 | 0 | 3/3 | 0.1151 | 0.1151 |
| test_corridors | visual | full_rule | 3/3 | 0 | 3/3 | 0.1268 | 0.1268 |
| test_corridors | visual | geometric | 3/3 | 0 | 3/3 | 0.1174 | 0.1174 |
| test_corridors | visual | linear | 3/3 | 0 | 3/3 | 0.1257 | 0.1257 |
| test_corridors | visual | no_age | 3/3 | 0 | 3/3 | 0.1228 | 0.1228 |
| test_corridors | visual | no_count | 3/3 | 0 | 3/3 | 0.1180 | 0.1180 |
| test_corridors | visual | no_variance | 3/3 | 0 | 3/3 | 0.1167 | 0.1167 |
| test_corridors | visual | nonlinear | 3/3 | 0 | 3/3 | 0.1190 | 0.1190 |

成功子集指标具有条件性。全部失败/无效运行仍在分母和 runs.csv 中；summary.json 另保留全部可观测片段、有效评价和成功子集三种口径。

## 配对比较

差值方向固定为 full 减对照。误差/长度/时间差为负表示该指标较低，但较短失败路线不能被解释成收益。

| 场景 | 对照 | 已执行配对/计划 | 含无效证据配对 | 合格成功率差 | 95%区间 |
|---|---|---:|---:|---:|---|
| static | geometric | 9/9 | 0 | 0.0000 | [0.0, 0.0] |
| static | linear | 9/9 | 0 | 0.0000 | [0.0, 0.0] |
| static | nonlinear | 9/9 | 0 | 0.0000 | [0.0, 0.0] |
| static | no_variance | 9/9 | 1 | 0.1111 | [0.0, 0.3333333333333333] |
| static | no_count | 9/9 | 1 | 0.1111 | [0.0, 0.3333333333333333] |
| static | no_age | 9/9 | 0 | 0.0000 | [0.0, 0.0] |
| static | full_rule | 9/9 | 0 | 0.0000 | [0.0, 0.0] |

连续指标配对结果和逐对标识见 summary.json。重采样单位是完整运行；去程与回程不作两个独立样本。质量关系按地图、条件、方法分组，十个质量区间保留空格与低样本标记。

散点图在筛选质量值或误差之前，固定每 10 行取 1 行；各图注明实际显示比例。相关系数与十箱统计始终使用全量数据，抽样仅用于显示。动态三种场景分别配对汇总。

## 失败与证据无效运行

- test__test_corridors__laser__s105__no_variance: finite positive mission interval, goal and fixed frame transform required; independent_truth_coverage_insufficient; infrastructure_exception; measurement_bridge_diagnostics_do_not_cover_mission; measurement_bridge_unplanned_passthrough_or_missing_diagnostics; no_complete_mission_interval; unexpected_estimates_coordinate_frame; calibrated_mlp_never_participated; no_actual_module_one_quality_during_mission
- test__test_corridors__laser__s103__no_count: finite positive mission interval, goal and fixed frame transform required; independent_truth_coverage_insufficient; infrastructure_exception; measurement_bridge_diagnostics_do_not_cover_mission; measurement_bridge_unplanned_passthrough_or_missing_diagnostics; no_complete_mission_interval; unexpected_estimates_coordinate_frame; calibrated_mlp_never_participated; no_actual_module_one_quality_during_mission

## 解释范围

- AMCL measures laser localization navigation; multimodal quality scoring is not multimodal fused localization.
- Quality correlations are observational, not evidence of causation.
- Paired bootstrap resamples complete runs, not frames or mission legs.
- Few maps and seeds limit generalization; intervals do not establish broad significance.
- All planned/executed/invalid denominators are retained. Successful-only metrics are conditional.
- All-observed metrics may cover failed runs only before termination and must not be treated as mission-wide accuracy.
- mission_seconds uses the simulation source clock; wall_seconds reports compute-time performance separately.
