#!/usr/bin/env python3
"""Synthetic nano-UAV flights on the authors' floor plan.

The recordings S1-S10 of the paper are not published, so this script flies a
simulated drone through the map of the repository (data/map.h) and writes the
three headers of the offline mode in the formats given in the README:
  odom.h   timestamp [ms], x, y, z, roll, pitch, yaw
  scan.h   timestamp, 64 front ranges, 8 right, 8 back, 8 left [m, 0 = invalid]
  sem_q.h  timestamp, number of detections, 10 x (class, x1, y1, x2, y2, score)
plus truth.csv (timestamp, x, y, yaw) for the evaluation only.

usage: simulate_flights.py GAP9_FOLDER OUTPUT_FOLDER [NUMBER_OF_FLIGHTS]
environment: CLUTTER=N adds N boxes that are not on the plan (default 0)
"""
import os
import re
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage
from skimage.graph import route_through_array

RES, ORIGIN_X, ORIGIN_Y = 0.05, -9.94, -7.688  # MCL_config.h
RATE, CAMERA_EVERY, DURATION = 15.0, 7, 120.0  # 15 Hz, about 2 Hz, seconds
SPEED, YAW_RATE = 0.4, 0.8  # m/s, rad/s
HEIGHT, CEILING = 0.9, 2.6
ZONES = np.array([0.39269908, 0.28049934, 0.16829961, 0.05609987,
                  -0.05609987, -0.16829961, -0.28049934, -0.39269908])  # MCL_utils.c
# Camera of the authors at 640 x 480 (comment in MCL_config.h), scaled by 0.4 to 256 x 192.
FX, FY, CX, CY = 587.30490585 * 0.4, 588.72041029 * 0.4, 121.573888788, 87.977499284

# class id: (bottom, top) height in metres; ids are the names stored in model/best.pt
OBJECT_HEIGHTS = {0: (0.0, 0.95), 1: (0.0, 2.0), 2: (0.0, 1.7), 3: (0.9, 2.0),
                  4: (0.0, 0.75), 6: (0.0, 1.3), 7: (0.0, 0.6), 8: (0.0, 0.8),
                  9: (0.0, 1.9), 11: (0.5, 1.1)}
PASSABLE = {1, 3, 11}  # open doorways; flat things on a wall
TOF_MAX, CAMERA_MAX = 4.0, 6.0


def load_header(path):
    text = path.read_text()
    rows, cols = map(int, re.search(r"\[(\d+)\]\s*\[(\d+)\]", text).groups())
    body = text[text.index("{"):]
    return np.array(re.findall(r"\d+", body), dtype=np.int64).reshape(rows, cols)


class World:
    """The annotated plan, with every object moved a little: the paper says that
    the annotations were drawn from memory and are not precise."""

    def __init__(self, gap9, rng, clutter=0):
        plan = load_header(gap9 / "data" / "map.h")
        distance = load_header(gap9 / "data" / "edt.h")
        self.rows, self.cols = plan.shape
        self.wall = distance == 0
        self.inside = (plan & 1) == 1
        self.low = np.full((len(OBJECT_HEIGHTS), *plan.shape), False)
        self.objects = []
        for layer, (cls, heights) in enumerate(OBJECT_HEIGHTS.items()):
            labels, count = ndimage.label((plan >> (cls + 1)) & 1)
            for k in range(1, count + 1):
                shift = (0, 0) if cls == 1 else np.round(rng.normal(0, 0.10 / RES, 2)).astype(int)
                v, u = np.nonzero(labels == k)
                v = np.clip(v + shift[0], 0, self.rows - 1)
                u = np.clip(u + shift[1], 0, self.cols - 1)
                keep = self.inside[v, u]
                v, u = v[keep], u[keep]
                if len(v) == 0:
                    continue
                self.objects.append((cls, heights, u, v))
                if cls not in PASSABLE:
                    self.low[layer, v, u] = True
        self.heights = list(OBJECT_HEIGHTS.values())
        if clutter:  # furniture that the plan does not know: tall boxes in free space
            extra = np.full(plan.shape, False)
            for v, u in rng.permutation(np.argwhere(self.inside))[:clutter]:
                h, w = rng.integers(8, 17, 2)  # 0.4 to 0.8 m
                extra[v:v + h, u:u + w] = True
            self.low = np.concatenate([self.low, (extra & self.inside)[None]])
            self.heights.append((0.0, 1.4))
        tall = np.zeros(plan.shape, bool)
        for layer, (_, top) in enumerate(self.heights):
            if top > HEIGHT - 0.2:
                tall |= self.low[layer]
        self.opaque = self.wall | tall
        clearance = ndimage.distance_transform_edt(self.inside & ~self.opaque) * RES
        self.flyable = clearance > 0.3
        labels, _ = ndimage.label(self.flyable)
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        self.flyable = labels == sizes.argmax()
        self.cost = np.where(self.flyable, 1.0 + 0.5 / np.maximum(clearance, 0.05), 1e6)

    def cell(self, x, y):
        u = np.round((np.asarray(x) - ORIGIN_X) / RES).astype(int)
        v = self.rows - np.round((np.asarray(y) - ORIGIN_Y) / RES).astype(int)
        return np.clip(u, 0, self.cols - 1), np.clip(v, 0, self.rows - 1)

    def metres(self, u, v):
        return u * RES + ORIGIN_X, (self.rows - v) * RES + ORIGIN_Y

    def ranges(self, x, y, z, yaw, azimuth, elevation):
        """Distance along the optical axis for each beam (what the VL53L5CX reports)."""
        ahead = np.arange(0.04, TOF_MAX + 0.02, 0.025)
        az, el = np.asarray(azimuth)[:, None], np.asarray(elevation)[:, None]
        side = np.tan(az) * ahead
        px = x + np.cos(yaw) * ahead - np.sin(yaw) * side
        py = y + np.sin(yaw) * ahead + np.cos(yaw) * side
        pz = z + np.tan(el) * ahead
        u, v = self.cell(px, py)
        hit = self.wall[v, u] | (pz <= 0) | (pz >= CEILING)
        for layer, (bottom, top) in enumerate(self.heights):
            hit |= self.low[layer][v, u] & (pz >= bottom) & (pz <= top)
        first = hit.argmax(axis=1)
        return np.where(hit.any(axis=1), ahead[first], 0.0)

    def seen(self, x, y, u, v):
        """Which of the cells (u, v) have a free line of sight from (x, y)?"""
        tx, ty = self.metres(u, v)
        n = 80
        s = np.linspace(0.0, 1.0, n)[None, :]
        pu, pv = self.cell(x + (tx[:, None] - x) * s, y + (ty[:, None] - y) * s)
        remaining = (1.0 - s) * np.hypot(tx - x, ty - y)[:, None]
        blocked = (self.opaque[pv, pu] & (remaining > 0.25)).any(axis=1)
        return ~blocked, tx, ty


def fly(world, rng):
    """True poses at RATE: random goals, shortest paths, look around at each goal."""
    free = np.argwhere(world.flyable)
    v, u = free[rng.integers(len(free))]
    x, y = world.metres(u, v)
    yaw = rng.uniform(-np.pi, np.pi)
    poses, steps, dt = [], int(DURATION * RATE), 1.0 / RATE
    while len(poses) < steps:
        goal = free[rng.integers(len(free))]
        path, _ = route_through_array(world.cost, (int(v), int(u)), tuple(int(g) for g in goal), geometric=True)
        path = np.array(path)
        px, py = world.metres(path[:, 1].astype(float), path[:, 0].astype(float))
        px, py = ndimage.uniform_filter1d(px, 7, mode="nearest"), ndimage.uniform_filter1d(py, 7, mode="nearest")
        i = 0
        while i < len(px) - 1 and len(poses) < steps:
            k = min(i + 8, len(px) - 1)
            want = np.arctan2(py[k] - y, px[k] - x)
            error = np.angle(np.exp(1j * (want - yaw)))
            yaw += np.clip(error, -YAW_RATE * dt, YAW_RATE * dt)
            if abs(error) < 0.7:
                travel = SPEED * dt
                while i < len(px) - 1 and travel > 0:
                    gap = np.hypot(px[i + 1] - x, py[i + 1] - y)
                    part = min(gap, travel)
                    if gap > 1e-9:
                        x += (px[i + 1] - x) * part / gap
                        y += (py[i + 1] - y) * part / gap
                    travel -= part
                    if gap <= part + 1e-9:
                        i += 1
            poses.append((x, y, yaw))
        turn = rng.choice([-1, 1]) * rng.uniform(np.pi / 2, 1.5 * np.pi)
        for _ in range(int(abs(turn) / (YAW_RATE * dt))):
            if len(poses) < steps:
                yaw += np.sign(turn) * YAW_RATE * dt
                poses.append((x, y, yaw))
        u, v = world.cell(x, y)
        u, v = int(u), int(v)
        if not world.flyable[v, u]:
            near = free[np.argmin(np.hypot(free[:, 0] - v, free[:, 1] - u))]
            v, u = int(near[0]), int(near[1])
    return np.array(poses)


def odometry(poses, rng):
    """Dead reckoning in its own frame: scale error, noise and slow yaw drift."""
    out = np.zeros_like(poses)
    scale = 1.0 + rng.normal(0, 0.03, 2)
    drift = rng.normal(0, 0.001)  # rad/s
    for i in range(1, len(poses)):
        dx, dy = poses[i, :2] - poses[i - 1, :2]
        c, s = np.cos(poses[i - 1, 2]), np.sin(poses[i - 1, 2])
        ahead = (c * dx + s * dy) * scale[0] + rng.normal(0, 0.002)
        side = (-s * dx + c * dy) * scale[1] + rng.normal(0, 0.002)
        turn = poses[i, 2] - poses[i - 1, 2] + drift / RATE + rng.normal(0, 0.001)
        c, s = np.cos(out[i - 1, 2]), np.sin(out[i - 1, 2])
        out[i] = out[i - 1] + (c * ahead - s * side, s * ahead + c * side, turn)
    out[:, 2] = np.angle(np.exp(1j * out[:, 2]))
    return out


def scan(world, pose, z, rng):
    x, y, yaw = pose
    c, s = np.cos(yaw), np.sin(yaw)
    grid_az = np.tile(ZONES, 8)
    grid_el = np.repeat(ZONES, 8)  # first row looks up, as the first image row
    middle = np.full(8, ZONES[4])
    parts = [world.ranges(x + 0.015 * c, y + 0.015 * s, z, yaw, grid_az, grid_el)]
    for turn in (-np.pi / 2, np.pi, np.pi / 2):  # right, back, left
        a = yaw + turn
        parts.append(world.ranges(x + 0.015 * np.cos(a), y + 0.015 * np.sin(a), z, a, ZONES, middle))
    r = np.concatenate(parts)
    lost = rng.random(r.shape) < 0.05 + 0.5 * np.clip((r - 2.5) / 1.5, 0, 1)
    noisy = r + rng.normal(0, 0.01 + 0.02 * r)
    return np.where((r > 0) & ~lost, np.maximum(noisy, 0.02), 0.0)


def detect(world, pose, z, rng):
    """Boxes of the objects in view, with misses, jitter and some false alarms."""
    x, y, yaw = pose
    found = []
    for cls, (bottom, top), u, v in world.objects:
        pick = slice(None, None, max(1, len(u) // 400))
        cu, cv = u[pick], v[pick]
        tx, ty = world.metres(cu, cv)
        ahead = np.cos(yaw) * (tx - x) + np.sin(yaw) * (ty - y)
        left = -np.sin(yaw) * (tx - x) + np.cos(yaw) * (ty - y)
        near = (ahead > 0.3) & (ahead < CAMERA_MAX)
        near &= np.abs(left) < ahead * 0.62
        if not near.any():
            continue
        clear, _, _ = world.seen(x, y, cu[near], cv[near])
        if clear.sum() < 3:
            continue
        d, l = ahead[near][clear], left[near][clear]
        column = CX - FX * l / d
        row_top = CY - FY * (top - z) / d
        row_bottom = CY - FY * (bottom - z) / d
        box = np.array([column.min(), row_top.min(), column.max(), row_bottom.max()])
        box = np.clip(box, 0, [256, 192, 256, 192])
        if box[2] - box[0] < 10 or box[3] - box[1] < 10 or rng.random() > 0.7:
            continue
        box = np.clip(box + rng.normal(0, 4, 4), 0, [256, 192, 256, 192])
        found.append((cls, *np.round(box), rng.uniform(0.4, 0.95)))
    if rng.random() < 0.05:
        a, b = np.sort(rng.uniform(0, 256, 2)), np.sort(rng.uniform(0, 192, 2))
        found.append((int(rng.choice(list(OBJECT_HEIGHTS))), a[0], b[0], a[1], b[1], rng.uniform(0.2, 0.7)))
    return sorted(found, key=lambda d: -d[5])[:10]


def write_header(path, name, table, extra=""):
    rows = ",\n".join("{" + ", ".join(repr(float(v)) for v in row) + "}" for row in table)
    path.write_text(f"float {name}[][{len(table[0])}] = {{{rows}}};\n{extra}")


def main():
    gap9, out = Path(sys.argv[1]), Path(sys.argv[2])
    flights = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    world = World(gap9, np.random.default_rng(2024), int(os.environ.get("CLUTTER", 0)))
    for k in range(1, flights + 1):
        rng = np.random.default_rng(1000 + k)
        folder = out / f"F{k}"
        folder.mkdir(parents=True, exist_ok=True)
        poses = fly(world, rng)
        odom = odometry(poses, rng)
        heights = HEIGHT + 0.03 * np.sin(np.arange(len(poses)) / 40.0) + rng.normal(0, 0.005, len(poses))
        times = 10000.0 + np.round(np.arange(len(poses)) * 1000.0 / RATE)
        scans = [np.r_[t, scan(world, p, z, rng)] for t, p, z in zip(times, poses, heights)]
        semantic, boxes = [], 0
        for i in range(0, len(poses), CAMERA_EVERY):
            found = detect(world, poses[i], heights[i], rng)
            if found:  # pred2header.py also leaves out images without detections
                boxes += len(found)
                row = [times[i], len(found)] + [v for d in found for v in d]
                semantic.append(row + [0.0] * (62 - len(row)))
        # smcl.c reads one row past the last detection; this row keeps the read inside the array.
        semantic.append([1e9] + [0.0] * 61)
        write_header(folder / "odom.h", "input_odom",
                     [[t, o[0], o[1], z, 0.0, 0.0, o[2]] for t, o, z in zip(times, odom, heights)])
        write_header(folder / "scan.h", "input_scan", scans)
        write_header(folder / "sem_q.h", "detection_input", semantic,
                     f"const int host_detection_rows = {len(semantic)};\n")
        checkpoints = np.c_[times, poses[:, :2], np.angle(np.exp(1j * poses[:, 2]))][::CAMERA_EVERY]
        np.savetxt(folder / "truth.csv", checkpoints, delimiter=",", fmt="%.4f")
        length = np.hypot(*np.diff(poses[:, :2], axis=0).T).sum()
        valid = np.mean([(s[33:41] > 0).sum() + (s[65:] > 0).sum() for s in scans])
        drift = np.hypot(*(odom[-1, :2] - rotate(poses[-1, :2] - poses[0, :2], -poses[0, 2])))
        print(f"F{k}: {len(poses)} frames, {length:.1f} m, {len(semantic) - 1} images with {boxes} boxes, "
              f"{valid:.1f} of 32 range beams valid, odometry end error {drift:.2f} m", flush=True)


def rotate(p, a):
    return np.array([np.cos(a) * p[0] - np.sin(a) * p[1], np.sin(a) * p[0] + np.cos(a) * p[1]])


if __name__ == "__main__":
    main()
