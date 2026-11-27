"""Realistic-perception layer for the concurrent Nav2 runs (replaces ground-truth localization).

Per robot k (true pose from Gazebo /rk/odom, used only to simulate sensors):
  * /rk/scan   2-D lidar, 180 beams over 360 deg, 0.1-30 m (UTM-30LX class), 10 Hz, Gaussian range noise
               (sd 0.02 m), 1% dropouts. Rays are cast against the world's occupancy map (the same geometry the
               Gazebo walls are built from), the other robots (0.3 m discs) and pedestrians (0.25 m discs).
  * odom -> base_link TF on /rk/tf: wheel odometry, body-frame drift model (~3.6% of distance, see K_T below). AMCL publishes map -> odom,
               so Nav2 only ever sees the estimated pose.
Pedestrians (optional, n > 0): kinematic discs walking 1.0 m/s toward random free cells (new goal when blocked),
  published on /peds; perceived by the lidar only (no physics); the runner logs robot-pedestrian clearance.
Usage: sensor_sim.py <dir> [n_pedestrians]"""
import sys, math
import numpy as np
import yaml
import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from sensor_msgs.msg import LaserScan
from geometry_msgs.msg import TransformStamped, PoseArray, Pose
from tf2_msgs.msg import TFMessage
from PIL import Image

D = sys.argv[1]
NPED = int(sys.argv[2]) if len(sys.argv) > 2 else 0
NB, RMIN, RMAX, SD, DROP = 180, 0.1, 30.0, 0.02, 0.01
R_ROBOT, R_PED, V_PED = 0.30, 0.25, 1.0
rng = np.random.default_rng(12345)
# odometry error (per robot): random walks with variance linear in distance / turned angle (rate-independent), plus a
# fixed wheel-scale error (sd 1%) and curvature bias (sd 0.1 deg/m). Calibrated offline: 80 m out-and-back with a U-turn
# ends 2.9 m (mean; p95 6.3 m) and 7 deg off, i.e. ~3.6% of distance travelled.
K_T, K_RT, K_R = 0.01, 3e-5, 4.3e-4
SCALE = rng.normal(0, 0.01, 3); BIAS = np.radians(rng.normal(0, 0.1, 3))

meta = yaml.safe_load(open(f"{D}/maps/map.yaml"))
img = np.array(Image.open(f"{D}/maps/{meta['image']}"))
RES = float(meta["resolution"]); OX, OY = meta["origin"][0], meta["origin"][1]
OCC = img < 128                                       # occupied cells (row 0 = top = max y)
H, W = OCC.shape
FREE_CELLS = np.argwhere(~OCC)


def occ_at(x, y):
    c = np.floor((x - OX) / RES).astype(int); r = np.floor(H - (y - OY) / RES).astype(int)
    inside = (c >= 0) & (c < W) & (r >= 0) & (r < H)
    out = np.ones_like(x, bool)
    out[inside] = OCC[r[inside], c[inside]]
    return out


STEP = RES * 0.5
TS = np.arange(RMIN, RMAX, STEP)
ANG = -math.pi + 2 * math.pi * np.arange(NB) / NB


def cast(x, y, th, discs):
    a = th + ANG
    ca, sa = np.cos(a), np.sin(a)
    px = x + np.outer(ca, TS); py = y + np.outer(sa, TS)
    hit = occ_at(px.ravel(), py.ravel()).reshape(px.shape)
    idx = np.where(hit.any(1), hit.argmax(1), -1)
    rng_ = np.where(idx >= 0, TS[np.maximum(idx, 0)], np.inf)
    for (dx_, dy_, rad) in discs:                       # analytic ray-disc intersection
        ox, oy = dx_ - x, dy_ - y
        t = ox * ca + oy * sa
        h2 = ox * ox + oy * oy - t * t
        ok = (t > 0) & (h2 <= rad * rad)
        d = t - np.sqrt(np.maximum(rad * rad - h2, 0))
        rng_ = np.where(ok & (d > RMIN) & (d < rng_), d, rng_)
    noisy = rng_ + rng.normal(0, SD, NB)
    noisy[rng.random(NB) < DROP] = np.inf
    noisy[(noisy < RMIN) | (noisy > RMAX)] = np.inf
    return noisy


def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


class Sensors(Node):
    def __init__(self):
        super().__init__("sensor_sim", parameter_overrides=[rclpy.parameter.Parameter("use_sim_time", value=True)])
        self.true = [None] * 3; self.prev = [None] * 3; self.odo = [[0.0, 0.0, 0.0] for _ in range(3)]
        self.init = [False] * 3
        for k in range(3):
            self.create_subscription(Odometry, f"/r{k}/odom", lambda m, k=k: self.on_gt(k, m), 50)
        self.scan_pub = [self.create_publisher(LaserScan, f"/r{k}/scan", 10) for k in range(3)]
        self.tf_pub = [self.create_publisher(TFMessage, f"/r{k}/tf", 50) for k in range(3)]
        self.ped_pub = self.create_publisher(PoseArray, "/peds", 10)
        self.peds = [dict(p=self.rand_free(), goal=self.rand_free()) for _ in range(NPED)]
        self.create_timer(0.1, self.tick_scan)
        self.create_timer(0.02, self.tick_odom)
        self.last_t = None

    def rand_free(self):
        r, c = FREE_CELLS[rng.integers(len(FREE_CELLS))]
        return np.array([OX + (c + 0.5) * RES, OY + (H - 1 - r + 0.5) * RES])

    def on_gt(self, k, m):
        q = m.pose.pose.orientation
        th = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        self.true[k] = (m.pose.pose.position.x, m.pose.pose.position.y, th)

    def tick_odom(self):
        now = self.get_clock().now()
        for k in range(3):
            t = self.true[k]
            if t is None:
                continue
            if self.prev[k] is None or not self.init[k]:
                self.prev[k] = t; self.init[k] = True; self.odo[k] = list(t)
            else:
                px, py, pth = self.prev[k]; x, y, th = t
                dtr = math.hypot(x - px, y - py)
                if dtr > 0.5:                              # teleport between dispatches: no odometry increment
                    self.prev[k] = t
                else:
                    # wheel odometry measures forward travel and heading change in the body frame (lateral slip is
                    # unobserved); noise variance grows linearly with distance / angle, so drift is rate-independent
                    d = (x - px) * math.cos(pth) + (y - py) * math.sin(pth)
                    dth = wrap(th - pth)
                    n_d = d * (1 + SCALE[k]) + rng.normal(0, math.sqrt(K_T * abs(d)) + 1e-12)
                    n_th = dth + BIAS[k] * abs(d) + rng.normal(0, math.sqrt(K_R * abs(dth) + K_RT * abs(d)) + 1e-12)
                    ox, oy, oth = self.odo[k]
                    mid = oth + n_th / 2
                    ox += n_d * math.cos(mid); oy += n_d * math.sin(mid); oth = wrap(oth + n_th)
                    self.odo[k] = [ox, oy, oth]; self.prev[k] = t
            ox, oy, oth = self.odo[k]
            tf = TransformStamped(); tf.header.stamp = now.to_msg(); tf.header.frame_id = "odom"; tf.child_frame_id = "base_link"
            tf.transform.translation.x, tf.transform.translation.y = ox, oy
            tf.transform.rotation.z, tf.transform.rotation.w = math.sin(oth / 2), math.cos(oth / 2)
            self.tf_pub[k].publish(TFMessage(transforms=[tf]))

    def tick_scan(self):
        now = self.get_clock().now()
        t = now.nanoseconds * 1e-9
        dt = 0.1 if self.last_t is None else max(0.0, min(0.5, t - self.last_t)); self.last_t = t
        for pd in self.peds:
            d = pd["goal"] - pd["p"]; L = np.linalg.norm(d)
            if L < 0.3:
                pd["goal"] = self.rand_free(); continue
            nxt = pd["p"] + d / L * min(L, V_PED * dt)
            if occ_at(np.array([nxt[0]]), np.array([nxt[1]]))[0]:
                pd["goal"] = self.rand_free()
            else:
                pd["p"] = nxt
        pa = PoseArray(); pa.header.stamp = now.to_msg(); pa.header.frame_id = "map"
        for pd in self.peds:
            p = Pose(); p.position.x, p.position.y = float(pd["p"][0]), float(pd["p"][1]); pa.poses.append(p)
        self.ped_pub.publish(pa)
        for k in range(3):
            if self.true[k] is None:
                continue
            x, y, th = self.true[k]
            discs = [(self.true[o][0], self.true[o][1], R_ROBOT) for o in range(3) if o != k and self.true[o] is not None]
            discs += [(pd["p"][0], pd["p"][1], R_PED) for pd in self.peds]
            r = cast(x, y, th, discs)
            m = LaserScan(); m.header.stamp = now.to_msg(); m.header.frame_id = "base_link"
            m.angle_min, m.angle_increment = float(ANG[0]), 2 * math.pi / NB; m.angle_max = float(ANG[-1])
            m.range_min, m.range_max, m.scan_time = RMIN, RMAX, 0.1
            m.ranges = [float(v) for v in r]
            self.scan_pub[k].publish(m)


rclpy.init(); rclpy.spin(Sensors())
