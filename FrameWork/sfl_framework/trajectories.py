import os
import random

import numpy as np

OBS_LEN = 50
PRED_LEN = 25


def list_sequences(data_dir):
    return sorted(os.listdir(data_dir))


def sequences_for_client(data_dir, client_num, num_clients):
    sequences = list_sequences(data_dir)
    return sequences[client_num - 1::num_clients]


def read_tracks(gt_file):
    tracks = {}
    with open(gt_file) as f:
        for line in f:
            parts = line.split(",")
            frame = int(parts[0])
            vehicle = parts[1]
            x = float(parts[2]) + float(parts[4]) / 2
            y = float(parts[3]) + float(parts[5]) / 2
            if vehicle not in tracks:
                tracks[vehicle] = {}
            tracks[vehicle][frame] = (x, y)
    return tracks


def make_samples(track):
    samples = []
    length = OBS_LEN + PRED_LEN

    for start in range(min(track), max(track) + 1, 10):
        frames = range(start, start + length)

        if not all(frame in track for frame in frames):
            continue

        last_x, last_y = track[start + OBS_LEN - 1]
        sample = []
        for frame in frames:
            x, y = track[frame]
            sample.append(x - last_x)
            sample.append(y - last_y)
        samples.append(sample)
    return samples


def load_samples(data_dir, sequences):
    samples = []
    for name in sequences:
        gt_file = os.path.join(data_dir, name, "gt", "gt.txt")
        tracks = read_tracks(gt_file)
        for track in tracks.values():
            samples += make_samples(track)
    return samples


def client_samples(data_dir, client_num, num_clients):
    sequences = list_sequences(data_dir)

    if num_clients <= len(sequences):
        return load_samples(data_dir, sequences_for_client(data_dir, client_num, num_clients))

    sequence = sequences[(client_num - 1) % len(sequences)]
    copies = num_clients // len(sequences) + 1
    part = (client_num - 1) // len(sequences)
    return load_samples(data_dir, [sequence])[part::copies]

