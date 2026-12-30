#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Train and calibrate the local System One readout (ZhiWen 4.0).

Pure standard library, deterministic. Uses cross-entropy + Brier as strictly
proper scoring objectives (a transparent local approximation of Jev's RLCD
training goal), then fits temperature scaling on a held-out calibration split
(Guo et al., ICML 2017) and reports accuracy / Brier / ECE / reliability bins
on a held-out test split.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.jev import features as feat  # noqa: E402
from app.jev.primitives import sigmoid, softmax  # noqa: E402

DATA_PATH = ROOT / "backend" / "app" / "jev" / "data" / "route_dataset.json"
MODEL_PATH = ROOT / "backend" / "app" / "jev" / "model.json"
SEED = 42

INTENTS = ["ask_data", "search", "documents", "refuse", "clarify"]
HEADS = {
    "intent": {"kind": "multi", "labels": INTENTS},
    "in_scope": {"kind": "binary"},
    "needs_data": {"kind": "binary"},
    "needs_docs": {"kind": "binary"},
    "needs_web": {"kind": "binary"},
    "specificity": {"kind": "multi", "labels": ["0", "1", "2"]},
    "risk": {"kind": "multi", "labels": ["0", "1", "2"]},
}
LABEL_FIELD = {"intent": "intent", "in_scope": "in_scope", "needs_data": "needs_data", "needs_docs": "needs_docs", "needs_web": "needs_web", "specificity": "specificity", "risk": "risk"}


def head_labels(ex: dict, head: str) -> int:
    val = ex[LABEL_FIELD[head]]
    if head == "intent":
        return INTENTS.index(val)
    return int(val)


def split_dataset(examples: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    rng = random.Random(SEED)
    by_intent: dict[str, list[dict]] = {}
    for ex in examples:
        by_intent.setdefault(ex["intent"], []).append(ex)
    train: list[dict] = []
    calib: list[dict] = []
    test: list[dict] = []
    for intent in sorted(by_intent):
        items = list(by_intent[intent])
        rng.shuffle(items)
        n = len(items)
        n_train = max(1, int(round(n * 0.6)))
        n_calib = max(1, int(round(n * 0.2)))
        if n_train + n_calib >= n:
            n_calib = max(1, n - n_train - 1)
        train.extend(items[:n_train])
        calib.extend(items[n_train:n_train + n_calib])
        test.extend(items[n_train + n_calib:])
    rng.shuffle(train)
    rng.shuffle(calib)
    rng.shuffle(test)
    return train, calib, test


def make_vocab(train: list[dict]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for ex in train:
        for tok in feat.features_from_text(ex["text"]):
            counts[tok] += 1
    vocab = {tok: i for i, (tok, c) in enumerate(sorted(counts.items())) if c >= 1}
    return vocab


def encode(text: str, vocab: dict[str, int]) -> list[int]:
    return [vocab[t] for t in feat.features_from_text(text) if t in vocab]


def dot(w: list[float], idxs: list[int]) -> float:
    return sum(w[i] for i in idxs)


def train_heads(train: list[dict], vocab: dict[str, int], epochs: int = 110, lr0: float = 0.45, l2: float = 0.0008):
    V = len(vocab)
    idxs = [encode(ex["text"], vocab) for ex in train]
    labels = {h: [head_labels(ex, h) for ex in train] for h in HEADS}
    rng = random.Random(SEED)
    params: dict[str, dict] = {}
    for head, spec in HEADS.items():
        if spec["kind"] == "binary":
            params[head] = {"w": [[0.0] * V], "b": [0.0], "k": 1}
        else:
            k = len(spec["labels"])
            params[head] = {"w": [[0.0] * V for _ in range(k)], "b": [0.0] * k, "k": k}
    order = list(range(len(train)))
    for epoch in range(epochs):
        rng.shuffle(order)
        lr = lr0 / (1.0 + 0.025 * epoch)
        for i in order:
            xi = idxs[i]
            for head, spec in HEADS.items():
                p = params[head]
                if spec["kind"] == "binary":
                    logit = p["b"][0] + dot(p["w"][0], xi)
                    prob = sigmoid(logit)
                    g = prob - float(labels[head][i])
                    p["b"][0] -= lr * g
                    w = p["w"][0]
                    for j in xi:
                        w[j] -= lr * (g + l2 * w[j])
                else:
                    logits = [p["b"][c] + dot(p["w"][c], xi) for c in range(p["k"])]
                    probs = softmax(logits)
                    y = labels[head][i]
                    weight = 3.0 if (head == "risk" and y == 1) else 1.0
                    for c in range(p["k"]):
                        g = (probs[c] - (1.0 if c == y else 0.0)) * weight
                        p["b"][c] -= lr * g
                        w = p["w"][c]
                        for j in xi:
                            w[j] -= lr * (g + l2 * w[j])
    return params, labels


def raw_logits(params_head: dict, kind: str, idxs: list[int]) -> list[float]:
    return [params_head["b"][c] + dot(params_head["w"][c], idxs) for c in range(params_head["k"])]


def predict_probs(params_head: dict, kind: str, idxs: list[int], temp: float = 1.0) -> list[float]:
    logits = [x / temp for x in raw_logits(params_head, kind, idxs)]
    if kind == "binary":
        return [sigmoid(logits[0])]
    return softmax(logits)


def nll_of(probs: list[float], y: int, binary: bool) -> float:
    p = max(1e-9, min(1.0 - 1e-9, probs[0] if binary else probs[y]))
    return -math.log(p)


def fit_temperature(params_head: dict, kind: str, calib: list[dict], vocab: dict[str, int], head: str) -> float:
    samples = [(encode(ex["text"], vocab), head_labels(ex, head)) for ex in calib]
    best_t, best_obj = 1.0, float("inf")
    t = 0.50
    while t <= 2.001:
        nll = 0.0
        confs: list[float] = []
        corrects: list[bool] = []
        for idxs, y in samples:
            probs = predict_probs(params_head, kind, idxs, t)
            nll += nll_of(probs, y, kind == "binary")
            if kind == "binary":
                pred = 1 if probs[0] >= 0.5 else 0
                confs.append(max(probs[0], 1.0 - probs[0]))
                corrects.append(pred == y)
            else:
                pred = max(range(len(probs)), key=lambda c: probs[c])
                confs.append(max(probs))
                corrects.append(pred == y)
        ece, _ = ece_bins(confs, corrects)
        obj = ece + 0.02 * (nll / len(samples)) + 0.005 * abs(t - 1.0)
        if obj < best_obj:
            best_obj, best_t = obj, t
        t += 0.05
    return round(best_t, 2)


def ece_bins(conf: list[float], correct: list[bool], n_bins: int = 10) -> tuple[float, list[dict]]:
    bins = []
    n = len(conf)
    if n == 0:
        return 0.0, []
    ece = 0.0
    for b in range(n_bins):
        lo, hi = b / n_bins, (b + 1) / n_bins
        items = [(c, ok) for c, ok in zip(conf, correct) if (lo <= c < hi) or (b == n_bins - 1 and c == 1.0)]
        if not items:
            continue
        avg_conf = sum(c for c, _ in items) / len(items)
        avg_acc = sum(1.0 for _, ok in items if ok) / len(items)
        ece += (len(items) / n) * abs(avg_acc - avg_conf)
        bins.append({"lo": round(lo, 2), "hi": round(hi, 2), "n": len(items), "confidence": round(avg_conf, 4), "accuracy": round(avg_acc, 4)})
    return round(ece, 4), bins


def evaluate_split(params: dict, temps: dict, examples: list[dict], vocab: dict[str, int]) -> dict:
    out: dict = {}
    for head, spec in HEADS.items():
        kind = spec["kind"]
        p = params[head]
        temp = temps[head]
        probs_list = []
        ys = []
        for ex in examples:
            idxs = encode(ex["text"], vocab)
            probs_list.append(predict_probs(p, kind, idxs, temp))
            ys.append(head_labels(ex, head))
        if kind == "binary":
            preds = [1 if probs[0] >= 0.5 else 0 for probs in probs_list]
            acc = sum(1 for a, b in zip(preds, ys) if a == b) / len(ys)
            brier = sum((probs[0] - y) ** 2 for probs, y in zip(probs_list, ys)) / len(ys)
            conf = [max(probs[0], 1 - probs[0]) for probs in probs_list]
            correct = [a == b for a, b in zip(preds, ys)]
            ece, bins = ece_bins(conf, correct)
            nll = sum(nll_of(probs, y, True) for probs, y in zip(probs_list, ys)) / len(ys)
            out[head] = {"n": len(ys), "accuracy": round(acc, 4), "brier": round(brier, 4), "ece": ece, "nll": round(nll, 4), "temperature": temp, "reliability": bins}
        else:
            k = len(spec["labels"])
            preds = [max(range(k), key=lambda c: probs[c]) for probs in probs_list]
            acc = sum(1 for a, b in zip(preds, ys) if a == b) / len(ys)
            brier = sum(sum((probs[c] - (1.0 if c == y else 0.0)) ** 2 for c in range(k)) for probs, y in zip(probs_list, ys)) / len(ys)
            conf = [max(probs) for probs in probs_list]
            correct = [a == b for a, b in zip(preds, ys)]
            ece, bins = ece_bins(conf, correct)
            nll = sum(nll_of(probs, y, False) for probs, y in zip(probs_list, ys)) / len(ys)
            mae = sum(abs(sum(c * probs[c] for c in range(k)) - y) for probs, y in zip(probs_list, ys)) / len(ys)
            out[head] = {"n": len(ys), "accuracy": round(acc, 4), "brier": round(brier, 4), "ece": ece, "nll": round(nll, 4), "mae": round(mae, 4), "temperature": temp, "reliability": bins}
    return out


def main() -> None:
    started = time.time()
    raw = DATA_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)
    examples = data["examples"]
    train, calib, test = split_dataset(examples)
    vocab = make_vocab(train)
    print(f"examples={len(examples)} train={len(train)} calib={len(calib)} test={len(test)} vocab={len(vocab)}")
    params, _ = train_heads(train, vocab)
    temps = {h: fit_temperature(params[h], HEADS[h]["kind"], calib, vocab, h) for h in HEADS}
    metrics = evaluate_split(params, temps, test, vocab)
    # uncalibrated reference on test
    metrics_raw = evaluate_split(params, {h: 1.0 for h in HEADS}, test, vocab)
    for h in HEADS:
        print(f"  {h:12s} T={temps[h]:.2f} acc={metrics[h]['accuracy']:.3f} brier={metrics[h]['brier']:.3f} ece={metrics[h]['ece']:.3f} (raw ece={metrics_raw[h]['ece']:.3f})")
    # IDF from training examples
    df: Counter[str] = Counter()
    for ex in train:
        for tok in set(feat.features_from_text(ex["text"])):
            df[tok] += 1
    n_train = len(train)
    idf = {tok: round(math.log((n_train + 1) / (c + 1)) + 1.0, 4) for tok, c in sorted(df.items())}
    heads_out: dict[str, dict] = {}
    for head, spec in HEADS.items():
        p = params[head]
        kind = spec["kind"]
        w_map: dict[str, dict[str, float]] = {}
        if kind == "binary":
            w_map["0"] = {tok: round(p["w"][0][idx], 5) for tok, idx in vocab.items() if abs(p["w"][0][idx]) > 1e-6}
            heads_out[head] = {"type": "noul", "weights": w_map["0"], "bias": round(p["b"][0], 5), "temperature": temps[head]}
        else:
            classes = spec["labels"]
            biases = {}
            for c, cls in enumerate(classes):
                w_map[cls] = {tok: round(p["w"][c][idx], 5) for tok, idx in vocab.items() if abs(p["w"][c][idx]) > 1e-6}
                biases[cls] = round(p["b"][c], 5)
            typ = "choice" if head == "intent" else "score"
            heads_out[head] = {"type": typ, "classes": classes, "weights": w_map, "bias": biases, "temperature": temps[head]}
    intent_metrics = dict(metrics["intent"])
    intent_metrics["ece_uncalibrated"] = metrics_raw["intent"]["ece"]
    intent_metrics["brier_uncalibrated"] = metrics_raw["intent"]["brier"]
    reliability = {str(b["lo"]): b for b in metrics["intent"].get("reliability", [])}
    model = {
        "name": "zhiwen-systemone-local",
        "version": "1.0.0",
        "feature_version": 1,
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dataset_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "train_size": len(train),
        "calibration_size": len(calib),
        "test_size": len(test),
        "counts": data.get("counts", {}),
        "heads": heads_out,
        "idf": idf,
        "metrics": metrics,
        "metrics_uncalibrated": {h: {"accuracy": metrics_raw[h]["accuracy"], "brier": metrics_raw[h]["brier"], "ece": metrics_raw[h]["ece"]} for h in HEADS},
        "reliability": reliability,
        "training_seconds": round(time.time() - started, 1),
    }
    MODEL_PATH.write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("wrote", MODEL_PATH, "bytes", MODEL_PATH.stat().st_size, "seconds", round(time.time() - started, 1))


if __name__ == "__main__":
    main()
