# Frozen supplementary exposure cohort, registered before collecting outcomes

Purpose: original test_corridors routes did not enter the prescribed degradation
zone. Original 192 static cases and their results stay unchanged. This supplement
corrects measurement exposure coverage; it does not select a model, cost setting,
controller, route or favorable outcome from the test data.

Exactly 72 additional cases: test_corridors x seeds 103/104/105 x
visual/laser/combined x geometric/linear/nonlinear/full/no_variance/no_count/no_age/full_rule.
The entire matrix is fixed before dispatch; no result-selected omissions.
The existing 243-case primary matrix remains separate.

Only three condition JSON zone bounds change to the existing map bounds. The
noise strengths remain EXACTLY the original values: laser_sigma=.08 m,
dropout=.45, visual_blur=9, exposure=.35 for applicable modalities. Fixed world,
map, mission, AMCL, module-one features, MLP, mapping, plugin and Nav2 parameters
remain unchanged. Source-time physics integration .002 s, nominal 4x wall speed.
No artificial quality fields, truth-noise pose proxy or online true-error inputs.

Same frozen model SHA-256:
ac0d84d20189dbf5757cd9b964f88d20290a0da304c8c6823489d248503f95de.
full_rule uses rule fusion; geometric disables the cost layer; all others use
the same frozen MLP with the same method-specific frozen cost parameters.
New noise seeds are 103..105. Stock AMCL does not expose a random seed.

Two isolated workers, ROS domains91/92 and Gazebo ports11591/11592.
Each case retains the standard raw bag, measurement-payload pairs, graph and TF
identity audits, independent truth and estimation, quality maps and outcomes.
Verify actual faulted-frame counts for every case. Startup-only failures may be
restarted at most once under the existing policy; all first attempts retained.
Navigation failure is never retried for better outcomes.

These outcomes are reported as a separate coverage cohort. The original matrix's
lack of exposure remains visible and is not rewritten as a successful condition.
