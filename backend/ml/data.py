import hashlib
import json
from pathlib import Path
from app.nlp.emotion_engine import LABELS


def fingerprint(text):
    return hashlib.sha256(" ".join(text.casefold().split()).encode()).hexdigest()


def read_rows(path, allowed_labels=None, allow_empty_labels=False):
    allowed_labels = LABELS if allowed_labels is None else allowed_labels
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError(f"Empty dataset: {path}")
    for row in rows:
        if not isinstance(row.get("text"), str) or not row["text"].strip():
            raise ValueError("Each record needs nonempty text")
        labels = row.get("labels")
        if not isinstance(labels, list) or (not labels and not allow_empty_labels) or any(label not in allowed_labels for label in labels):
            raise ValueError("labels must be a nonempty list of GoEmotions label names")
    return rows


def assert_disjoint(splits):
    hashes = {name: {fingerprint(r["text"]) for r in rows} for name, rows in splits.items()}
    names = list(hashes)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            overlap = hashes[a] & hashes[b]
            if overlap:
                raise ValueError(f"Leakage: {len(overlap)} duplicate texts between {a} and {b}")


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_rows(path, rows):
    Path(path).write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8", newline="\n")
