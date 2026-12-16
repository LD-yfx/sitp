# Independent dynamic cohort v2: event infrastructure correction

This addendum retains research protocol 1.3's 27 dynamic runs: test_ring, seeds
100/101/102, partial_block/full_block/sensor_recovery, geometric/linear/full.
Same frozen model SHA-256 ac0d84d20189dbf5757cd9b964f88d20290a0da304c8c6823489d248503f95de;
same navigation/scoring/cost parameters, 0.002 s physics integration, nominal
4x wall-time speed. Static test results do not select any parameter here.

The first dynamic cohort is retained as an interrupted infrastructure experiment:
Gazebo DeleteEntity acknowledgment took up to 1.58 source seconds at accelerated
speed. All 27 cases are therefore rerun uniformly in a new immutable cohort.
No successful first-cohort case substitutes for any new-cohort case.

Obstacle events remain at source epoch+8 s / +28 s. The coordinator now calls
pause_physics, executes the real SpawnEntity/DeleteEntity service, and calls
unpause_physics. Each service phase has a 5 s wall timeout; pause/mutation errors
always request unpause and invalidate the event. Source request/reply lateness
must still be <= 0.5 s. Wall durations and phase history are saved. A wall-clock
pause never counts toward the >=1 SOURCE SECOND stopping criterion. Neither
pose, truth, Q, command nor costmap state schedules these mutations. Sensor
recovery still modifies actual measurements at the original source boundaries,
without pausing source time.

Physical effect and navigation response are distinct. Event acknowledgment alone
is not a detour, stop or recovery. Actual plans, motion, contact and raw/output
sensor payloads determine those outcomes, including no-effect and failures.
The partial barrier may miss the initial chosen homotopy; all such outcomes
remain in the formal matrix. A separately preregistered development-only detour
demonstration does not enter this cohort or select model/controller parameters.

Original protocol: results/.../test_v1/snapshots/protocol.tar.gz.
Implementation, installed runtime, maps, model and this addendum are frozen in
dynamic_v2/manifest.json and its five snapshot archives before execution.
