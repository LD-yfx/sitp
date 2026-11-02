# 独立定位研究实验汇总

**这是 AMCL/实际配置定位器下的导航评估；多模态质量评分不等于多模态融合定位。相关性不证明因果。**

计划 192 次；执行 192 次；未执行 0 次；证据无效 4 次；有效试验中定位评价不完整 0 次；合格成功 186 次。

| 地图 | 条件 / 动态场景 | 方法 | 已执行/计划 | 无效 | 合格成功/已执行 | 定位覆盖合格RMSE均值 m | 成功子集RMSE均值 m |
|---|---|---|---:|---:|---:|---:|---:|
| test_corridors | combined | full | 3/3 | 0 | 3/3 | 0.1218 | 0.1218 |
| test_corridors | combined | full_rule | 3/3 | 0 | 3/3 | 0.1226 | 0.1226 |
| test_corridors | combined | geometric | 3/3 | 0 | 3/3 | 0.1190 | 0.1190 |
| test_corridors | combined | linear | 3/3 | 0 | 3/3 | 0.1180 | 0.1180 |
| test_corridors | combined | no_age | 3/3 | 0 | 3/3 | 0.1206 | 0.1206 |
| test_corridors | combined | no_count | 3/3 | 0 | 3/3 | 0.1178 | 0.1178 |
| test_corridors | combined | no_variance | 3/3 | 0 | 3/3 | 0.1159 | 0.1159 |
| test_corridors | combined | nonlinear | 3/3 | 0 | 3/3 | 0.1257 | 0.1257 |
| test_corridors | laser | full | 3/3 | 0 | 3/3 | 0.1192 | 0.1192 |
| test_corridors | laser | full_rule | 3/3 | 0 | 3/3 | 0.1147 | 0.1147 |
| test_corridors | laser | geometric | 3/3 | 0 | 3/3 | 0.1237 | 0.1237 |
| test_corridors | laser | linear | 3/3 | 1 | 2/3 | 0.1132 | 0.1132 |
| test_corridors | laser | no_age | 3/3 | 0 | 3/3 | 0.1249 | 0.1249 |
| test_corridors | laser | no_count | 3/3 | 0 | 3/3 | 0.1247 | 0.1247 |
| test_corridors | laser | no_variance | 3/3 | 0 | 3/3 | 0.1269 | 0.1269 |
| test_corridors | laser | nonlinear | 3/3 | 0 | 3/3 | 0.1239 | 0.1239 |
| test_corridors | normal | full | 3/3 | 0 | 3/3 | 0.1268 | 0.1268 |
| test_corridors | normal | full_rule | 3/3 | 0 | 3/3 | 0.1145 | 0.1145 |
| test_corridors | normal | geometric | 3/3 | 0 | 3/3 | 0.1250 | 0.1250 |
| test_corridors | normal | linear | 3/3 | 0 | 3/3 | 0.1222 | 0.1222 |
| test_corridors | normal | no_age | 3/3 | 0 | 3/3 | 0.1240 | 0.1240 |
| test_corridors | normal | no_count | 3/3 | 0 | 3/3 | 0.1223 | 0.1223 |
| test_corridors | normal | no_variance | 3/3 | 0 | 3/3 | 0.1221 | 0.1221 |
| test_corridors | normal | nonlinear | 3/3 | 0 | 3/3 | 0.1254 | 0.1254 |
| test_corridors | visual | full | 3/3 | 0 | 3/3 | 0.1153 | 0.1153 |
| test_corridors | visual | full_rule | 3/3 | 0 | 3/3 | 0.1172 | 0.1172 |
| test_corridors | visual | geometric | 3/3 | 0 | 3/3 | 0.1191 | 0.1191 |
| test_corridors | visual | linear | 3/3 | 0 | 3/3 | 0.1139 | 0.1139 |
| test_corridors | visual | no_age | 3/3 | 0 | 3/3 | 0.1219 | 0.1219 |
| test_corridors | visual | no_count | 3/3 | 0 | 3/3 | 0.1204 | 0.1204 |
| test_corridors | visual | no_variance | 3/3 | 0 | 3/3 | 0.1228 | 0.1228 |
| test_corridors | visual | nonlinear | 3/3 | 0 | 3/3 | 0.1285 | 0.1285 |
| test_ring | combined | full | 3/3 | 0 | 3/3 | 0.0858 | 0.0858 |
| test_ring | combined | full_rule | 3/3 | 0 | 3/3 | 0.0865 | 0.0865 |
| test_ring | combined | geometric | 3/3 | 0 | 3/3 | 0.0760 | 0.0760 |
| test_ring | combined | linear | 3/3 | 0 | 3/3 | 0.0894 | 0.0894 |
| test_ring | combined | no_age | 3/3 | 0 | 3/3 | 0.0854 | 0.0854 |
| test_ring | combined | no_count | 3/3 | 0 | 3/3 | 0.0842 | 0.0842 |
| test_ring | combined | no_variance | 3/3 | 0 | 3/3 | 0.0829 | 0.0829 |
| test_ring | combined | nonlinear | 3/3 | 0 | 3/3 | 0.0846 | 0.0846 |
| test_ring | laser | full | 3/3 | 0 | 3/3 | 0.0840 | 0.0840 |
| test_ring | laser | full_rule | 3/3 | 0 | 3/3 | 0.0837 | 0.0837 |
| test_ring | laser | geometric | 3/3 | 0 | 3/3 | 0.0816 | 0.0816 |
| test_ring | laser | linear | 3/3 | 0 | 3/3 | 0.0836 | 0.0836 |
| test_ring | laser | no_age | 3/3 | 0 | 3/3 | 0.0824 | 0.0824 |
| test_ring | laser | no_count | 3/3 | 0 | 3/3 | 0.0896 | 0.0896 |
| test_ring | laser | no_variance | 3/3 | 0 | 3/3 | 0.0856 | 0.0856 |
| test_ring | laser | nonlinear | 3/3 | 0 | 3/3 | 0.0849 | 0.0849 |
| test_ring | normal | full | 3/3 | 1 | 2/3 | 0.0864 | 0.0864 |
| test_ring | normal | full_rule | 3/3 | 0 | 3/3 | 0.0837 | 0.0837 |
| test_ring | normal | geometric | 3/3 | 0 | 3/3 | 0.0798 | 0.0798 |
| test_ring | normal | linear | 3/3 | 0 | 3/3 | 0.0870 | 0.0870 |
| test_ring | normal | no_age | 3/3 | 0 | 3/3 | 0.0846 | 0.0846 |
| test_ring | normal | no_count | 3/3 | 0 | 3/3 | 0.0853 | 0.0853 |
| test_ring | normal | no_variance | 3/3 | 0 | 3/3 | 0.0845 | 0.0845 |
| test_ring | normal | nonlinear | 3/3 | 0 | 2/3 | 0.0852 | 0.0871 |
| test_ring | visual | full | 3/3 | 0 | 3/3 | 0.0873 | 0.0873 |
| test_ring | visual | full_rule | 3/3 | 1 | 1/3 | 0.0859 | 0.0832 |
| test_ring | visual | geometric | 3/3 | 0 | 3/3 | 0.0848 | 0.0848 |
| test_ring | visual | linear | 3/3 | 0 | 3/3 | 0.0855 | 0.0855 |
| test_ring | visual | no_age | 3/3 | 0 | 3/3 | 0.0870 | 0.0870 |
| test_ring | visual | no_count | 3/3 | 0 | 3/3 | 0.0864 | 0.0864 |
| test_ring | visual | no_variance | 3/3 | 0 | 3/3 | 0.0911 | 0.0911 |
| test_ring | visual | nonlinear | 3/3 | 1 | 2/3 | 0.0871 | 0.0871 |

成功子集指标具有条件性。全部失败/无效运行仍在分母和 runs.csv 中；summary.json 另保留全部可观测片段、有效评价和成功子集三种口径。

## 配对比较

差值方向固定为 full 减对照。误差/长度/时间差为负表示该指标较低，但较短失败路线不能被解释成收益。

| 场景 | 对照 | 已执行配对/计划 | 含无效证据配对 | 合格成功率差 | 95%区间 |
|---|---|---:|---:|---:|---|
| static | geometric | 24/24 | 1 | -0.0417 | [-0.125, 0.0] |
| static | linear | 24/24 | 2 | 0.0000 | [-0.125, 0.125] |
| static | nonlinear | 24/24 | 2 | 0.0417 | [-0.08333333333333333, 0.20833333333333334] |
| static | no_variance | 24/24 | 1 | -0.0417 | [-0.125, 0.0] |
| static | no_count | 24/24 | 1 | -0.0417 | [-0.125, 0.0] |
| static | no_age | 24/24 | 1 | -0.0417 | [-0.125, 0.0] |
| static | full_rule | 24/24 | 2 | 0.0417 | [-0.08333333333333333, 0.16666666666666666] |

连续指标配对结果和逐对标识见 summary.json。重采样单位是完整运行；去程与回程不作两个独立样本。质量关系按地图、条件、方法分组，十个质量区间保留空格与低样本标记。

散点图在筛选质量值或误差之前，固定每 10 行取 1 行；各图注明实际显示比例。相关系数与十箱统计始终使用全量数据，抽样仅用于显示。动态三种场景分别配对汇总。

## 失败与证据无效运行

- test__test_corridors__laser__s101__linear: finite positive mission interval, goal and fixed frame transform required; independent_truth_coverage_insufficient; infrastructure_exception; measurement_bridge_diagnostics_do_not_cover_mission; measurement_bridge_unplanned_passthrough_or_missing_diagnostics; no_complete_mission_interval; unexpected_estimates_coordinate_frame; calibrated_mlp_never_participated; no_actual_module_one_quality_during_mission
- test__test_ring__visual__s101__nonlinear: finite positive mission interval, goal and fixed frame transform required; independent_truth_coverage_insufficient; infrastructure_exception; measurement_bridge_diagnostics_do_not_cover_mission; measurement_bridge_unplanned_passthrough_or_missing_diagnostics; no_complete_mission_interval; unexpected_estimates_coordinate_frame; calibrated_mlp_never_participated; no_actual_module_one_quality_during_mission
- test__test_ring__visual__s101__full_rule: finite positive mission interval, goal and fixed frame transform required; independent_truth_coverage_insufficient; infrastructure_exception; measurement_bridge_diagnostics_do_not_cover_mission; measurement_bridge_unplanned_passthrough_or_missing_diagnostics; no_complete_mission_interval; unexpected_estimates_coordinate_frame; no_actual_module_one_quality_during_mission
- test__test_ring__normal__s100__nonlinear: navigation_action_not_succeeded; true_goal_not_reached
- test__test_ring__visual__s100__full_rule: navigation_action_not_succeeded
- test__test_ring__normal__s101__full: finite positive mission interval, goal and fixed frame transform required; independent_truth_coverage_insufficient; infrastructure_exception; measurement_bridge_diagnostics_do_not_cover_mission; measurement_bridge_unplanned_passthrough_or_missing_diagnostics; no_complete_mission_interval; unexpected_estimates_coordinate_frame; calibrated_mlp_never_participated; no_actual_module_one_quality_during_mission

## 解释范围

- AMCL measures laser localization navigation; multimodal quality scoring is not multimodal fused localization.
- Quality correlations are observational, not evidence of causation.
- Paired bootstrap resamples complete runs, not frames or mission legs.
- Few maps and seeds limit generalization; intervals do not establish broad significance.
- All planned/executed/invalid denominators are retained. Successful-only metrics are conditional.
- All-observed metrics may cover failed runs only before termination and must not be treated as mission-wide accuracy.
- mission_seconds uses the simulation source clock; wall_seconds reports compute-time performance separately.
