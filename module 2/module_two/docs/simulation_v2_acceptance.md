# 独立全仿真算法开发与验收记录

日期：2026-11-01。范围：Gazebo传感器、编码器、独立AMCL和Nav2；全部新数据由仿真生成。工程闭环、固定矩阵和复现检查已实际运行；**未建立质量融合的稳定跨地图有效性，也未证明质量感知降低独立定位误差**。这些是本轮验收的负结果，不以必须正向为目标。

证据根目录记为 `R=results/simulation_v2_execution_20261031/`。总表：[315条完成记录](../results/simulation_v2_execution_20261031/delivery_index/completion.json)、[逐运行矩阵](../results/simulation_v2_execution_20261031/delivery_index/experiment_matrix_315.csv)、[可展示演示](../results/simulation_v2_execution_20261031/demo_gallery.html)。[复现说明](simulation_v2_reproduction.md)给出干净构建、完整入口、原版本恢复和离线复算命令。

## 五项任务的验收

| 项目 | 结论 | 核心证据（相对R） |
|---|---|---|
| 1. 完整独立闭环 | 已完成实际链路、MLP校准、插件作用和架构审计 | model_v1/；final_runtime_smoke/；actual_layer_effect_full.json；loaded_process_code_audit.json；live_architecture_85.json |
| 2. 质量与独立误差 | 验证和修正后复验已执行；**稳定有效性未通过** | calibration_analysis_v1/；static_analysis_resolved/quality_run_correlations.csv；exposure_analysis_resolved/；constant_quality_diagnostic/ |
| 3. 对照与消融 | 固定主243和独立覆盖补充72均已执行并可评价；3次真实导航失败保留 | delivery_index/；validated_primary_report/；exposure_analysis_first_attempts/；exposure_analysis_resolved/ |
| 4. 独立动态闭环 | 实体、测量、改道、停止和释放恢复均有独立实际证据；短时封路无停止也保留 | dynamic_v2/；dynamic_analysis_recorded_bounds/；development_event_probes/；validated_primary_report/development_mechanism_probes.csv；validated_demos/ |
| 5. 工程复现和材料 | 干净构建、完整检查、输入快照恢复、原始指标复算和材料已完成；归档整体校验单独保存，避免清单自引用 | final_clean_build.log；delivery_checks/；delivery_colcon_test_result.log；restoration_verified.json；selected_metric_verification_v2.json；sha256_manifest.json；外部归档verification.json |

第2项不能标记为“算法有效性已经证明”。本轮完成了验证流程和一次面向独立AMCL的模型修正，复验显示该修正仍有泛化失败。未根据测试结果再次调参选择有利模型。后续算法周期需要扩展开发集的真实AMCL失定位/大误差样本、审查局部化器相关特征及空间前瞻质量定义，并另留未见测试集；本轮测试集不能继续用于选优。

## 已运行的矩阵和数据划分

原协议195次为D24+主比较72+消融72+动态27。用户要求的nonlinear和规则融合对照各增24，主矩阵修订为243。实际主矩阵：D24、静态T192、动态E27。

主243首次有238条有效、235次导航成功，5次在目标发送前发生生命周期启动故障。按保留首次结果、同代码/模型/参数最多重启一次的规则补充5条，最终243条有效、240次导航成功。三个有效导航失败分别为：

- calibration__dev_rooms__laser__s2__geometric；
- test__test_ring__normal__s100__nonlinear；
- test__test_ring__visual__s100__full_rule。

这三次未按导航结果重跑。开发24条均保留，包括失败运行；dev_asymmetric/dev_rooms、四条件、种子0/1共16条训练，种子2共8条验证。测试地图test_ring/test_corridors、种子100/101/102在训练与参数选择之外。

原走廊测试固定路线未经过局部退化区，因此其名义退化条件不能当作实际曝光。额外预登记72条覆盖补充：同一冻结模型，test_corridors、新种子103/104/105、三种退化条件、八方法；仅把退化范围改为整张地图，sigma=.08、dropout=.45、blur=9、exposure=.35等强度保持不变。首次70有效/成功，另2次前置启动故障各原条件重启一次，最终72有效/成功。相同源时间戳的测量载荷审计确认 **72/72实际施加了规定退化，未退化通道保持原样**，见delivery_index/exposure_payload_audit.json。

合计315个固定条件均有有效记录，312次导航成功，7次启动重试另存首次记录。主矩阵与覆盖补充**不混合估计收益**。额外6次开发机制演示、快照恢复及最终运行检查不计入315的分母。

首个覆盖调度版本因空scenario参数在Gazebo启动前退出，72个CLI失败完整保留于exposure_supplement_v1，不计作已完成仿真。v2统一重新冻结，未按结果挑选替代。v2继承的基础地图索引与三个修改条件的差异由exposure_actual_worlds_sha256.json列出；每次运行inputs_sha256及冻结文件记录实际字节，新复现生成器会重建变体索引。

## 独立定位、MLP与插件

实际链路为 Gazebo图像/激光→模块一真实质量计算→新AMCL质量MLP→窗口统计图→模块二映射→Nav2质量层→规划与控制→物理运动。模型5输入、8个ReLU隐藏单元、1个sigmoid输出。监督目标是 `exp(-hypot(position_error/0.30m,yaw_error/10deg))`，误差只用于离线训练和评价；在线网络不订阅真值误差。

模型SHA-256：`ac0d84d20189dbf5757cd9b964f88d20290a0da304c8c6823489d248503f95de`。16训练/8验证按完整运行等权，250次L-BFGS达到预定迭代上限，优化器未满足收敛退出条件，如实保留。验证集质量目标MSE约0.004052，规则约0.020054；这不是定位RMSE改善，也不同于历史49.83%代理加权损失。

C++/Python推理在保存的实际记录上最大差约2.24e-12。最终干净安装的full模型已实际往返成功，位置RMSE约0.099122m、无检测到的包络接触，见final_runtime_smoke/result.json和明确记录源时钟边界的mission_interval.json。单次smoke不作收益结论。

几何方法实际关闭质量层，其余映射方法启用。full_rule使用规则融合，其余正式比较共享冻结MLP。实际模型、策略计数、cost_mode、gamma及插件类型/启用状态记录在每个result/navigation_parameters中。冻结的五类输入（code/runtime/config/maps/protocol）及SHA保存在各campaign/snapshots与manifest.json。

从实际bag逐包读取的集成审计显示：full远离静态障碍膨胀区的软代价格与模块二输出约99.716%一致，4367个非默认质量代价值采样全部对应；几何例约99.801%的对应自由格为零。见actual_layer_effect_full.json与actual_layer_effect_geometric.json。该证据证明层实际影响全局地图，不代表定位精度改善。

编码器来源经URDF、实际插件字节、上游3.9.0源码及运行记录核对，为轮速积分encoder模式0。离线初始坐标对齐后，编码器与真值相对XY误差RMSE约1.003m、最大约2.091m，同例AMCL RMSE约0.09745m，见encoder_nonideal_evaluation.json，不能把它解释为理想真值里程计。AMCL独占map→odom，差速驱动发布odom→base，Nav2控制器为唯一cmd_vel发布者；DDS GID和已退出重复发布者也在审计范围。world↔map固定为已知恒等变换，配对门限50ms，不拟合轨迹对齐。

AMCL只使用激光、地图和里程计。图像参与多模态质量评分，**没有实现视觉/激光位姿融合定位**。本模式w_laser=1/w_visual=0表示局部化器输入，不是网络归因或位姿融合权重。

## 对照、相关性与负结果

以下为主静态T的完整运行均值；失败记录仍包含在统计中。失败任务较短的路径/用时不能作为效率收益，成功子集和全部有效记录分别保存在完整报告。

| 方法 | 成功/24 | 平均位置RMSE(m) | 平均P95(m) | 路径(m) | 源时间(s) |
|---|---:|---:|---:|---:|---:|
| geometric | 24/24 | 0.101130 | 0.144210 | 28.946 | 88.091 |
| linear | 24/24 | 0.101957 | 0.144744 | 28.861 | 87.349 |
| nonlinear | 23/24 | 0.105724 | 0.146328 | 28.183 | 84.927 |
| full | 24/24 | 0.103106 | 0.145243 | 28.822 | 88.039 |
| no_variance | 24/24 | 0.103975 | 0.144126 | 28.780 | 87.040 |
| no_count | 24/24 | 0.103838 | 0.146374 | 28.811 | 86.968 |
| no_age | 24/24 | 0.103848 | 0.143981 | 28.824 | 87.440 |
| full_rule | 23/24 | 0.101106 | 0.142354 | 28.801 | 86.926 |

full相对geometric的位置RMSE平均差为+0.001977m，按24个匹配运行重采样的探索性95%区间约[-0.000891,+0.004642]m；未建立改善。覆盖补充每方法9次：full平均RMSE0.112843m，geometric0.112458m，二者均9/9成功，仍没有建立误差收益。所有315条有效记录均未检测到所定义的SDF圆形包络接触；碰撞统计是离线保守几何检测，不是力传感器测量。

以几何方法减少质量改变路线的选择影响，完整运行Spearman中位数如下；全部其他方法、分条件和10质量分箱均保存在相关CSV、run_macro分箱和图表中。

| 队列/地图 | 完整运行数 | Q_v当前 | Q_l当前 | Q_fused当前 | Q_fused后续1s最大误差 |
|---|---:|---:|---:|---:|---:|
| 主T test_ring | 12 | +0.317 | +0.226 | +0.060 | +0.064 |
| 主T test_corridors（局部退化未实际曝光） | 12 | -0.292 | -0.250 | -0.192 | -0.246 |
| 整图退化补充 test_corridors | 9 | -0.189 | -0.398 | +0.126 | +0.157 |

开发验证8运行的校准后当前误差相关中位数约-0.511、均为负，但独立测试未保持。补充中Q_l与当前误差9/9为负，Q_fused只有2/9为负。学习的上下文组合未稳定保持局部化器相关信号。另以仅D训练16运行均值形成的固定常数质量约0.74948做离线诊断，test_ring的MLP质量目标MSE与常数接近；见constant_quality_diagnostic/。该诊断不训练新模型，也不新增导航处理组。

必须保留的反例已实际出现：D中视觉退化使Q_v均值约0.621降到0.441，AMCL位置RMSE均值仅约0.0892m到0.0910m。视觉可用性与激光局部化误差不是同一个定义。新测试进一步显示，仅提高规则或质量目标拟合不能保证独立定位收益。

窗口地图主要记录已走过位置。主full平均已知网格比例约0.483%，大部分前方路线质量未知；其规划已知长度比例的运行中位数为0。未知风险大范围近似常数，不能凭在线轨迹后方的质量图预测尚未到达区域。传感器退化对健壮AMCL未产生大量大误差/失定位样本，也限制了失败质量校准。相关性不是因果证明，不将自身规划目标下降当成定位误差改善。

## 动态机制的实际证据

正式27次中，partial_block/full_block/sensor_recovery各9次，均取得有效往返记录。实体调用保存request/reply时间括号和服务响应；传感器9/9验证原始与处理后测量确实改变并恢复。partial_block只有3/9观察到规定的下路到上路规划拓扑变化，其他无作用结果保留。正式20秒封路窗口中9/9均未出现持续停止，不能据事件执行成功声称停止成立。

为补齐实际遇障机制，预登记dev_asymmetric的6例：三种方法下路障碍8—28秒、全封路8—70秒，模型、代价与导航参数不变。三例下路障碍均有规划下→上变化及实际上路轨迹；geometric/linear在激活期间穿过中央横断面，full在释放后穿过，时刻分别保留。长封路linear与full实际停止并恢复，geometric因启动故障无效，不承担机制结论。

full在出现后17.77源秒确认持续停止，释放后约0.79源秒恢复；linear分别约18.086和0.816源秒。最后5秒封路阶段均无物理运动，释放前持续停止大于1秒。首次导航提前中止后，监督器按固定释放时刻重发同一目标一次；该策略对三方法相同，不按真值、质量或当前位置安排事件。这里是给定场景中的实测停止界限，不是一般安全保证或方法优越性。

为避免4倍时钟下实体删除的墙钟确认时间导致事件迟到，Gazebo物理事件执行pause→真实Spawn/Delete→resume，原0.5源秒门限保持不变；每阶段5秒墙钟超时和错误后恢复请求保留。墙钟暂停不计作源时钟持续停止。旧dynamic_v1及无效记录保留，整套27按新版本统一重跑，无成功子集替换。

## 复现、检查与交付边界

最终从新目录构建7包通过，见final_clean_build.log。ROS工作区223项检查零错误/失败/跳过；Python320项通过，1项缺失历史27张原图的可选检查保留跳过。此前一次DDS测试把volatile/best-effort TF当单发消息导致偶发丢失，已改为真实TF流式发布；5秒期限、GID身份、重复者退出后留痕断言保留，未删除关键测试。

315个选定有效运行的位置/航向RMSE与P95已从原始位姿重新计算，全部一致、容差1e-8，见selected_metric_verification_v2.json。旧动态复算误用第一目标起点，修正为原始捕获的任务边界后正式26条和演示5条均逐项一致，旧诊断保留。最终runner显式保存mission_interval.json和结果区间；没有为匹配指标拟合时间或位姿。

原版本恢复器已验证五类快照逐文件SHA，并在新安装位置实际完成full往返；证据restoration_verified.json、restored_closed_loop_probe/。AMCL本身未暴露随机种子，所以新的随机滤波运行不保证逐帧相同；保存记录的指标可确定复算。

315张实际CSV生成的累计质量图与在线窗口统计分别保存；累计图未反馈Nav2。数据、源码、模型、依赖、场景、分组、原始记录、失败和图表均以版本目录保留。历史27条bag未找回，本轮重新采集的数据和模型不与历史指标混用。

交付目录约定为 `/home/ld/sitp/sitp/local_artifacts/sitp_simulation_v2/delivery_independent_20261101/`：source_and_results.tar.gz、完整native_ros_install.tar.gz、运行树逐文件清单、artifacts.json及外部verification.json。项目内sha256_manifest.json记录归档时文件；归档校验记录独立保存，避免将自身校验写入被校验文件。最终归档是否通过，以verification.json的passed字段及final_acceptance.json为准。

本报告不认定真实机器人验证、多模态位姿融合定位或学校正式中期考核已通过。其结论限定为本轮独立仿真证据。
