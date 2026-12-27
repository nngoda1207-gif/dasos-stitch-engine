"""Colour clustering in Lab space: k-means++ on a sample, assignment to every pixel,
merging of near-identical clusters, and background detection."""

from __future__ import annotations

import numpy as np

from dasos_engine.analysis.palette import DELTA_E_MERGE, delta_e


def kmeans_lab(lab: np.ndarray, k: int, iters: int = 30, seed: int = 0,
               max_fit: int = 20000) -> tuple[np.ndarray, np.ndarray]:
    """lab: (N, 3). Returns (centers (k,3), labels (N,)). Deterministic for a given seed."""
    if k < 1:
        raise ValueError("k must be >= 1")
    n = lab.shape[0]
    rng = np.random.default_rng(seed)
    idx = rng.choice(n, size=min(n, max_fit), replace=False)
    sample = lab[idx]
    k = min(k, len(np.unique(sample.round(3), axis=0)))
    centers = [sample[rng.integers(len(sample))]]
    for _ in range(1, k):
        d2 = np.min([np.sum((sample - c) ** 2, axis=1) for c in centers], axis=0)
        if d2.sum() == 0:
            centers.append(sample[rng.integers(len(sample))])
        else:
            centers.append(sample[rng.choice(len(sample), p=d2 / d2.sum())])
    centers = np.array(centers, dtype=float)
    for _ in range(iters):
        d = np.sum((sample[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        assign = np.argmin(d, axis=1)
        new = centers.copy()
        for j in range(k):
            members = sample[assign == j]
            if len(members):
                new[j] = members.mean(axis=0)
        if np.allclose(new, centers, atol=1e-3):
            centers = new
            break
        centers = new
    labels = np.argmin(np.sum((lab[:, None, :] - centers[None, :, :]) ** 2, axis=2), axis=1)
    return centers, labels


def merge_close(labels: np.ndarray, lab: np.ndarray, threshold: float = DELTA_E_MERGE) -> np.ndarray:
    """Merge clusters whose mean colours differ by less than `threshold` (greedy, largest first)."""
    ids = [int(i) for i in np.unique(labels)]
    means = {i: lab[labels == i].mean(axis=0) for i in ids}
    counts = {i: int(np.sum(labels == i)) for i in ids}
    changed = True
    while changed:
        changed = False
        ids.sort(key=lambda i: -counts[i])
        for a_pos, a in enumerate(ids):
            for b in ids[a_pos + 1:]:
                if float(delta_e(means[a], means[b])) < threshold:
                    total = counts[a] + counts[b]
                    means[a] = (means[a] * counts[a] + means[b] * counts[b]) / total
                    counts[a] = total
                    labels = np.where(labels == b, a, labels)
                    ids.remove(b)
                    changed = True
                    break
            if changed:
                break
    _, relabelled = np.unique(labels, return_inverse=True)
    return relabelled.reshape(labels.shape)


def detect_background(labels: np.ndarray, lab_mean: dict[int, np.ndarray]) -> int | None:
    """The background is the lightest cluster that covers a large share of the image border.
    Returns None when no cluster looks like a background (for example a dark photo)."""
    border = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    best, best_score = None, 0.0
    for cid, mean in lab_mean.items():
        border_share = float(np.mean(border == cid))
        light = mean[0] / 100.0
        score = border_share * light
        if border_share > 0.35 and light > 0.7 and score > best_score:
            best, best_score = cid, score
    return best
