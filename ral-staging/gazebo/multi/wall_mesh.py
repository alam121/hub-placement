"""Extrude an occupancy grid's wall rectangles into ONE binary STL mesh (1 m tall), so Gazebo treats all walls
as a single collision shape (thousands of separate boxes stall the physics engine's first step).
Usage: wall_mesh.py <occ.npy (True = occupied)> <res_m> <out.stl>"""
import sys, struct
import numpy as np
sys.path.insert(0, "/home/claude/gz")
from make_worlds import boxes


def box_tris(x0, x1, y0, y1, z0=0.0, z1=1.0):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [(v[a], v[b], v[c]) for a, b, c in f]


def write(occ, res, out):
    H = occ.shape[0]; tris = []
    for (c0, c1, r0, r1) in boxes(occ):
        tris += box_tris(c0 * res, c1 * res, (H - r1) * res, (H - r0) * res)
    with open(out, "wb") as f:
        f.write(b"wall mesh".ljust(80, b" ")); f.write(struct.pack("<I", len(tris)))
        for t in tris:
            a, b, c = (np.array(p) for p in t); n = np.cross(b - a, c - a); n = n / (np.linalg.norm(n) + 1e-12)
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
    return len(tris)


if __name__ == "__main__":
    occ = np.load(sys.argv[1]).astype(bool)
    print("triangles", write(occ, float(sys.argv[2]), sys.argv[3]))
