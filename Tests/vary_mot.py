"""A MOT felvételek módosított változata, ahol a járművek nem egyenletes sebességgel haladnak.
A járművek fele változó sebességgel megy (fékez és gyorsít), a másik fele egyszer lelassít, megáll, majd újra elindul.
A pálya alakja ugyanaz marad, csak az időzítés változik.
Futtatás: python3 Tests/vary_mot.py  ->  DATA/mot_train_var és DATA/mot_test_var
"""
import os
import random
import shutil

import numpy as np

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "DATA")


def read_gt(path):
    # járművenként a sorok: képkocka, bal, felső, szélesség, magasság
    tracks = {}
    with open(path) as f:
        for line in f:
            p = line.split(",")
            tracks.setdefault(p[1], []).append([int(p[0]), float(p[2]), float(p[3]), float(p[4]), float(p[5])])
    for vehicle in tracks:
        tracks[vehicle].sort()
    return tracks


def split_runs(rows):
    # hézag nélküli szakaszokra bontás (ahol minden képkockán látszik a jármű)
    runs = [[rows[0]]]
    for row in rows[1:]:
        if row[0] == runs[-1][-1][0] + 1:
            runs[-1].append(row)
        else:
            runs.append([row])
    return runs


def variable_speed(length, rng):
    # 50 képkockánként (2 másodpercenként) egy új sebesség 0,3x és 1,7x között, közte egyenletes átmenet
    knots = np.arange(0, length + 50, 50)
    values = [rng.uniform(0.3, 1.7) for _ in knots]
    return np.interp(np.arange(length), knots, values)


def stop_and_go(length, rng, original_length):
    # 25 képkocka alatt megáll, 25-50 képkockát áll, majd 25 képkocka alatt újra eléri az eredeti sebességet
    speed = np.ones(length)
    start = rng.randint(0, max(0, original_length - 75))
    stop = rng.randint(25, 50)
    speed[start:start + 25] = np.linspace(1, 0, 25)
    speed[start + 25:start + 25 + stop] = 0
    speed[start + 25 + stop:start + 50 + stop] = np.linspace(0, 1, 25)
    return speed


def warp(run, speed):
    # az új k. képkockán a jármű ott van, ahová az eredeti pályán a sebességek összegéig eljutott
    run = np.array(run)
    n = len(run)
    position = np.concatenate([[0], np.cumsum(speed)])
    position = position[position <= n - 1]
    new = []
    for k, t in enumerate(position):
        values = [np.interp(t, np.arange(n), run[:, col]) for col in range(1, 5)]
        new.append([int(run[0, 0]) + k] + values)
    return new


def vary_folder(src, dst):
    rng = random.Random(0)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    for seq in sorted(os.listdir(src)):
        os.makedirs(os.path.join(dst, seq, "gt"))
        shutil.copy(os.path.join(src, seq, "seqinfo.ini"), os.path.join(dst, seq, "seqinfo.ini"))
        tracks = read_gt(os.path.join(src, seq, "gt", "gt.txt"))
        lines = []
        for vehicle, rows in tracks.items():
            stopping = rng.random() < 0.5
            for run in split_runs(rows):
                length = int(len(run) / 0.3) + 100
                if stopping:
                    speed = stop_and_go(length, rng, len(run))
                else:
                    speed = variable_speed(length, rng)
                for frame, left, top, w, h in warp(run, speed):
                    lines.append(f"{frame},{vehicle},{left:.2f},{top:.2f},{w:.2f},{h:.2f},1,1,1\n")
        with open(os.path.join(dst, seq, "gt", "gt.txt"), "w") as f:
            f.writelines(lines)
        print(f"{seq}: {len(tracks)} jármű, {len(lines)} sor")


vary_folder(os.path.join(DATA, "mot_train"), os.path.join(DATA, "mot_train_var"))
vary_folder(os.path.join(DATA, "mot_test"), os.path.join(DATA, "mot_test_var"))
