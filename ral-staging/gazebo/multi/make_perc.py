"""Derive realistic-perception copies of a round: same pairs (dispatches) and reachability, but
   - no ground-truth TF from Gazebo (bridge drops tf_gt); sensor_sim.py publishes drifting odometry and lidar;
   - AMCL per robot (map -> odom), seeded at the robot's spawn pose; costmap obstacle layers read the lidar;
   - lifecycle manager also brings up AMCL.
Usage: make_perc.py <src_round> <dst_round> <rtf> [layouts...]"""
import sys, os, shutil, glob, re
import yaml

SRC, DST, RTF = sys.argv[1], sys.argv[2], float(sys.argv[3])
B = "/home/claude/gz/multi/exact"
lays = sys.argv[4:] or sorted(os.path.basename(p.rstrip("/")) for p in glob.glob(f"{B}/{SRC}/*/") if "willow" not in p)


class NoAlias(yaml.SafeDumper):
    def ignore_aliases(self, data): return True


AMCL = dict(use_sim_time=True, alpha1=0.05, alpha2=0.05, alpha3=0.05, alpha4=0.05, alpha5=0.05,
            base_frame_id="base_link", odom_frame_id="odom", global_frame_id="map", scan_topic="scan", map_topic="map",
            laser_model_type="likelihood_field", laser_likelihood_max_dist=2.0, laser_max_range=30.0, laser_min_range=0.1,
            max_beams=90, min_particles=300, max_particles=1500, pf_err=0.05, pf_z=0.99,
            recovery_alpha_fast=0.0, recovery_alpha_slow=0.0, resample_interval=1,
            robot_model_type="nav2_amcl::DifferentialMotionModel", save_pose_rate=0.5, sigma_hit=0.2,
            tf_broadcast=True, transform_tolerance=1.0, update_min_a=0.1, update_min_d=0.1,
            z_hit=0.5, z_max=0.05, z_rand=0.5, z_short=0.05, set_initial_pose=False)

for L in lays:
    s, d = f"{B}/{SRC}/{L}", f"{B}/{DST}/{L}"
    if os.path.exists(d): shutil.rmtree(d)
    os.makedirs(d)
    for f in ("pairs.json", "bridge.yaml"):
        shutil.copy(f"{s}/{f}", d)
    shutil.copytree(f"{s}/maps", f"{d}/maps")
    for extra in ("walls.stl", "clearance.npy"):
        if os.path.exists(f"{s}/{extra}"): shutil.copy(f"{s}/{extra}", d)
    w = open(f"{s}/world.sdf").read().replace(f"{s}/walls.stl", f"{d}/walls.stl")
    w = re.sub(r"<real_time_factor>[\d.]+</real_time_factor>", f"<real_time_factor>{RTF}</real_time_factor>", w)
    open(f"{d}/world.sdf", "w").write(w)
    br = yaml.safe_load(open(f"{d}/bridge.yaml"))
    br = [e for e in br if "tf_gt" not in e["gz_topic_name"]]
    open(f"{d}/bridge.yaml", "w").write(yaml.dump(br, Dumper=NoAlias))
    for k in range(3):
        p = yaml.safe_load(open(f"{s}/nav2_r{k}.yaml"))
        ns = f"/r{k}"
        for key in list(p):
            if "map_server" in key:
                p[key]["ros__parameters"]["yaml_filename"] = f"{d}/maps/map.yaml"
            if "costmap" in key:
                ol = p[key]["ros__parameters"].get("obstacle_layer")
                if ol:
                    ol["observation_sources"] = "scan"
                    src = ol.pop("fleet"); src["topic"] = f"{ns}/scan"; src["obstacle_max_range"] = 6.0; src["raytrace_max_range"] = 10.0
                    ol["scan"] = src
            if "lifecycle_manager" in key:
                nn = p[key]["ros__parameters"]["node_names"]
                if "amcl" not in nn: nn.insert(1, "amcl")
        m = re.search(r'name="robot%d"><pose>([-\d.]+) ([-\d.]+)' % k, w)
        am = dict(AMCL, set_initial_pose=True, initial_pose=dict(x=float(m.group(1)), y=float(m.group(2)), z=0.0, yaw=0.0))
        p[f"{ns}/amcl"] = {"ros__parameters": am}
        open(f"{d}/nav2_r{k}.yaml", "w").write(yaml.dump(p, Dumper=NoAlias))
    print("made", d)
