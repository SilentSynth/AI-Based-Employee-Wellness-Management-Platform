import numpy as np


def training_positive_weights(rows, labels, cap=6.0, power=0.5, allow_empty_labels=False):
    if not rows or not labels:
        raise ValueError("Training records and labels must be nonempty")
    if not np.isfinite(cap) or cap < 1 or not np.isfinite(power) or not 0 <= power <= 1:
        raise ValueError("Expected cap >= 1 and weighting power between zero and one")
    label_set = set(labels)
    if any(not isinstance(row.get('labels'),list) or (not row['labels'] and not allow_empty_labels)
           or not set(row['labels']) <= label_set for row in rows):
        raise ValueError("Training data contains missing or unsupported labels")
    support = np.asarray([sum(label in row["labels"] for row in rows) for label in labels])
    ratio = (len(rows) - support) / np.maximum(support, 1)
    weights = np.clip(ratio ** power, 1, cap)
    weights[support == 0] = 1
    return {"weights": weights.astype(float).tolist(), "support": support.astype(int).tolist(),
            "cap": float(cap), "power": float(power), "records": len(rows)}
