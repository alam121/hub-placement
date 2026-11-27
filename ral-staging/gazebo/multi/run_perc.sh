#!/bin/bash
# run_perc.sh <dir> -- as run_exact.sh, but AMCL + simulated lidar/odometry (sensor_sim.py) instead of ground-truth TF
D=$1
cd /home/claude/gz
source env.sh
LOG=$D/logs; mkdir -p $LOG
gz sim -s -r $D/world.sdf > $LOG/gz.log 2>&1 &
sleep 5
ros2 run ros_gz_bridge parameter_bridge --ros-args -p config_file:=$D/bridge.yaml > $LOG/bridge.log 2>&1 &
for k in ${ROBOTS:-0 1 2}; do
  NS=/r$k; P=$D/nav2_r$k.yaml
  R="-r /tf:=$NS/tf -r /tf_static:=$NS/tf_static"
  ros2 run nav2_amcl amcl --ros-args -r __ns:=$NS $R --params-file $P > $LOG/amcl$k.log 2>&1 &
  for N in "nav2_map_server map_server" "nav2_planner planner_server" "nav2_controller controller_server" "nav2_behaviors behavior_server" "nav2_bt_navigator bt_navigator"; do
    set -- $N
    ros2 run $1 $2 --ros-args -r __ns:=$NS $R --params-file $P > $LOG/${2}_$k.log 2>&1 &
  done
  ros2 run nav2_lifecycle_manager lifecycle_manager --ros-args -r __ns:=$NS -r __node:=lifecycle_manager_navigation $R --params-file $P > $LOG/lifecycle_$k.log 2>&1 &
done
python3 /home/claude/gz/multi/sensor_sim.py $D ${PEDS:-0} > $LOG/fleet.log 2>&1 &
sleep 20
PERC=1 python3 /home/claude/gz/multi/exact_runner.py $D ${REPS:-1} 2>&1 | tee $LOG/runner.log
/home/claude/gz/cleanup.sh
