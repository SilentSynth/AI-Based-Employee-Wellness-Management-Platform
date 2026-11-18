"""Optional local residual classifier for a frozen DistilBERT feature extractor."""
import hashlib
import json
from pathlib import Path

import torch
from torch import nn

from app.nlp.taxonomy import artifact_labels


def make_adapter(input_size, hidden_size):
    return nn.Sequential(nn.LayerNorm(input_size), nn.Linear(input_size, hidden_size),
                         nn.ReLU(), nn.Dropout(.3), nn.Linear(hidden_size, 1))


def _digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _sidecar_path(root, spec):
    name = spec['file']
    if Path(name).name != name or '/' in name or '\\' in name:
        raise ValueError('Residual weights must be a local artifact filename')
    return Path(root) / name


def checkpoint_hash(root, metadata):
    base = _digest(Path(root) / 'model.safetensors')
    if metadata.get('residual_head'):
        sidecar = _digest(_sidecar_path(root, metadata['residual_head']))
        base = hashlib.sha256(('moodmentor-residual-v1:' + base + ':' + sidecar).encode()).hexdigest()
    if metadata.get('clause_evidence'):
        policy = json.dumps({'policy': metadata['clause_evidence'], 'threshold': float(metadata['threshold'])},
                            sort_keys=True, separators=(',', ':'))
        base = hashlib.sha256(('moodmentor-clause-v1:' + base + ':' + policy).encode()).hexdigest()
    return base  # Backward-compatible identity when no extensions are enabled.


class ResidualHead(nn.Module):
    def __init__(self, base, adapters, labels):
        super().__init__()
        self.base = base
        self.adapters = adapters
        self.labels = labels

    def forward(self, features):
        logits = self.base(features).clone()
        for label, adapter in self.adapters.items():
            logits[:, self.labels.index(label)] += adapter(features).squeeze(-1)
        return logits


def attach_residual_head(model, metadata, root):
    spec = metadata.get('residual_head')
    if not spec:
        return model
    from safetensors.torch import load_file
    labels = artifact_labels(metadata)
    selected = spec['labels']
    if (spec['version'] != 1 or len(selected) != len(set(selected)) or not selected
            or 'joy' in selected or not set(selected) <= set(labels)
            or not 1 <= int(spec['hidden_size']) <= 256):
        raise ValueError('Invalid non-Joy residual head specification')
    if int(spec['input_size']) != model.classifier.in_features:
        raise ValueError('Residual feature size differs from the model')
    adapters = nn.ModuleDict({label: make_adapter(spec['input_size'], spec['hidden_size']) for label in selected})
    adapters.load_state_dict(load_file(str(_sidecar_path(root, spec))), strict=True)
    model.classifier = ResidualHead(model.classifier, adapters, labels)
    return model
