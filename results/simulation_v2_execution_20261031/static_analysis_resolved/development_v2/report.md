# 独立定位研究实验汇总

**这是 AMCL/实际配置定位器下的导航评估；多模态质量评分不等于多模态融合定位。相关性不证明因果。**

计划 24 次；执行 24 次；未执行 0 次；证据无效 0 次；有效试验中定位评价不完整 0 次；合格成功 23 次。

| 地图 | 条件 / 动态场景 | 方法 | 已执行/计划 | 无效 | 合格成功/已执行 | 定位覆盖合格RMSE均值 m | 成功子集RMSE均值 m |
|---|---|---|---:|---:|---:|---:|---:|
| dev_asymmetric | combined | geometric | 3/3 | 0 | 3/3 | 0.0962 | 0.0962 |
| dev_asymmetric | laser | geometric | 3/3 | 0 | 3/3 | 0.0938 | 0.0938 |
| dev_asymmetric | normal | geometric | 3/3 | 0 | 3/3 | 0.0967 | 0.0967 |
| dev_asymmetric | visual | geometric | 3/3 | 0 | 3/3 | 0.0992 | 0.0992 |
| dev_rooms | combined | geometric | 3/3 | 0 | 3/3 | 0.0849 | 0.0849 |
| dev_rooms | laser | geometric | 3/3 | 0 | 2/3 | 0.0777 | 0.0797 |
| dev_rooms | normal | geometric | 3/3 | 0 | 3/3 | 0.0816 | 0.0816 |
| dev_rooms | visual | geometric | 3/3 | 0 | 3/3 | 0.0827 | 0.0827 |

成功子集指标具有条件性。全部失败/无效运行仍在分母和 runs.csv 中；summary.json 另保留全部可观测片段、有效评价和成功子集三种口径。

## 配对比较

差值方向固定为 full 减对照。误差/长度/时间差为负表示该指标较低，但较短失败路线不能被解释成收益。

| 场景 | 对照 | 已执行配对/计划 | 含无效证据配对 | 合格成功率差 | 95%区间 |
|---|---|---:|---:|---:|---|

连续指标配对结果和逐对标识见 summary.json。重采样单位是完整运行；去程与回程不作两个独立样本。质量关系按地图、条件、方法分组，十个质量区间保留空格与低样本标记。

散点图在筛选质量值或误差之前，固定每 10 行取 1 行；各图注明实际显示比例。相关系数与十箱统计始终使用全量数据，抽样仅用于显示。动态三种场景分别配对汇总。

## 失败与证据无效运行

- calibration__dev_rooms__laser__s2__geometric: navigation_action_not_succeeded; true_goal_not_reached

## 解释范围

- AMCL measures laser localization navigation; multimodal quality scoring is not multimodal fused localization.
- Quality correlations are observational, not evidence of causation.
- Paired bootstrap resamples complete runs, not frames or mission legs.
- Few maps and seeds limit generalization; intervals do not establish broad significance.
- All planned/executed/invalid denominators are retained. Successful-only metrics are conditional.
- All-observed metrics may cover failed runs only before termination and must not be treated as mission-wide accuracy.
- mission_seconds uses the simulation source clock; wall_seconds reports compute-time performance separately.
