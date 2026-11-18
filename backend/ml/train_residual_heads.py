"""CPU-only, training-split-only nonlinear corrections for Anger and Neutral."""
import argparse
import copy
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import torch
from scipy.special import expit, logit
from safetensors.torch import save_file
from sklearn.metrics import f1_score
from torch import nn
from transformers import AutoModelForSequenceClassification

from app.nlp.residual_head import make_adapter
from app.nlp.taxonomy import SIX_LABELS, artifact_labels
from ml.data import assert_disjoint, file_hash, read_rows
from ml.metrics import multilabel_metrics
from ml.refit_heads import select_head


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--model', required=True)
    p.add_argument('--data', required=True)
    p.add_argument('--features', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--epochs', type=int, default=15)
    p.add_argument('--patience', type=int, default=4)
    p.add_argument('--threads', type=int, default=4)
    args = p.parse_args()
    torch.set_num_threads(args.threads)
    torch.manual_seed(42)
    np.random.seed(42)
    root, data, feature_root, out = map(Path, [args.model, args.data, args.features, args.output])
    out.mkdir(parents=True, exist_ok=True)
    if (out / 'model').exists():
        raise ValueError('Use a fresh output folder')
    metadata = json.loads((root / 'milestone2.json').read_text())
    assert artifact_labels(metadata) == SIX_LABELS and not metadata.get('residual_head')
    rows = {s: read_rows(data / f'{s}.jsonl', SIX_LABELS) for s in ['train', 'validation']}
    assert_disjoint(rows)
    arrays, targets = {}, {}
    for split in rows:
        assert file_hash(data / f'{split}.jsonl') == metadata['data_hashes'][split]
        stamp = json.loads((feature_root / f'{split}_features.json').read_text())
        assert stamp['checkpoint_sha256'] == metadata['parent_checkpoint_sha256']
        assert stamp['rows_sha256'] == hashlib.sha256(json.dumps(rows[split], ensure_ascii=False).encode()).hexdigest()
        arrays[split] = np.load(feature_root / f'{split}_features.npy')
        targets[split] = np.asarray([[int(l in r['labels']) for l in SIX_LABELS] for r in rows[split]], dtype=np.float32)
    model = AutoModelForSequenceClassification.from_pretrained(root, local_files_only=True).eval()
    W = model.classifier.weight.detach().numpy().copy()
    B = model.classifier.bias.detach().numpy().copy()
    original_joy = (W[0].copy(), B[0].copy())
    X = {s: torch.from_numpy(a) for s, a in arrays.items()}
    y = {s: torch.from_numpy(a) for s, a in targets.items()}
    base_logits = {s: X[s] @ torch.from_numpy(W.T.copy()) + torch.from_numpy(B.copy()) for s in X}
    base_probabilities = expit(base_logits['validation'].numpy())
    selected_probabilities = base_probabilities.copy()
    selected_adapters = nn.ModuleDict()
    report = {'base_validation': multilabel_metrics(targets['validation'], base_probabilities, SIX_LABELS),
              'protocol': 'Train-only residual fitting; validation-only epoch/threshold selection. Frozen Joy/encoder. Test not read.',
              'source_model_sha256': file_hash(root / 'model.safetensors'), 'history': {}, 'selection': {}}
    for label in ['anger', 'neutral']:
        i = SIX_LABELS.index(label)
        torch.manual_seed(42 + i)
        adapter = make_adapter(X['train'].shape[1], 32)
        nn.init.zeros_(adapter[-1].weight)
        nn.init.zeros_(adapter[-1].bias)
        optimizer = torch.optim.AdamW(adapter.parameters(), lr=.001, weight_decay=.05)
        baseline_f1 = f1_score(targets['validation'][:, i], base_probabilities[:, i] >= .5, zero_division=0)
        best_score, best_state, stale = baseline_f1, copy.deepcopy(adapter.state_dict()), 0
        history = []
        for epoch in range(args.epochs):
            adapter.train()
            indices = torch.randperm(len(X['train']))
            total_loss = 0.
            for start in range(0, len(indices), 512):
                index = indices[start:start + 512]
                correction = adapter(X['train'][index]).squeeze(-1)
                logits = base_logits['train'][index, i] + correction
                loss = nn.functional.binary_cross_entropy_with_logits(logits, y['train'][index, i])
                loss = loss + .01 * correction.square().mean()
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                optimizer.step()
                total_loss += float(loss.detach()) * len(index)
            adapter.eval()
            with torch.inference_mode():
                val_correction = adapter(X['validation']).squeeze(-1)
                val_probabilities = torch.sigmoid(base_logits['validation'][:, i] + val_correction).numpy()
            at_half = f1_score(targets['validation'][:, i], val_probabilities >= .5, zero_division=0)
            # Unweighted BCE changes score offsets. Compare the same validation-tuned
            # decision policy as the linear candidates rather than rejecting calibration shifts.
            threshold_scores = [(float(t), f1_score(targets['validation'][:, i], val_probabilities >= t, zero_division=0))
                                for t in np.unique(np.append(np.arange(.10, .901, .025), .5))]
            best_threshold, score = max(threshold_scores, key=lambda pair: (pair[1], -abs(pair[0] - .5)))
            history.append({'epoch': epoch + 1, 'training_loss': total_loss / len(indices),
                            'validation_f1': float(score), 'validation_f1_at_05': float(at_half),
                            'validation_threshold': best_threshold})
            print(label, json.dumps(history[-1]), flush=True)
            if score > best_score + .0005:
                best_score, best_state, stale = float(score), copy.deepcopy(adapter.state_dict()), 0
            else:
                stale += 1
            if stale >= args.patience:
                break
        adapter.load_state_dict(best_state)
        adapter.eval()
        with torch.inference_mode():
            candidate_p = torch.sigmoid(base_logits['validation'][:, i] + adapter(X['validation']).squeeze(-1)).numpy()
        choice = select_head(targets['validation'][:, i], [
            {'name': 'unchanged_linear_head', 'probabilities': base_probabilities[:, i]},
            {'name': 'nonlinear_residual', 'probabilities': candidate_p}])
        if choice['index'] == 1:
            selected_adapters[label] = adapter
            probabilities = candidate_p
        else:
            probabilities = base_probabilities[:, i]
        B[i] -= logit(choice['threshold'])
        # Stable sigmoid of adjusted logits; preserve exactly the selected decision rule.
        with torch.inference_mode():
            correction = adapter(X['validation']).squeeze(-1).numpy() if choice['index'] == 1 else 0.
        selected_probabilities[:, i] = expit(base_logits['validation'][:, i].numpy() + correction - logit(choice['threshold']))
        report['selection'][label] = choice
        report['history'][label] = history
        print('SELECTED', label, json.dumps(choice), flush=True)
    export = out / 'model'
    shutil.copytree(root, export)
    assert np.array_equal(W[0], original_joy[0]) and B[0] == original_joy[1]
    with torch.no_grad():
        model.classifier.bias.copy_(torch.from_numpy(B))
    model.save_pretrained(export, safe_serialization=True)
    if len(selected_adapters):
        spec = {'version': 1, 'file': 'nonjoy_residual.safetensors', 'labels': list(selected_adapters.keys()),
                'input_size': int(X['train'].shape[1]), 'hidden_size': 32}
        save_file(selected_adapters.state_dict(), str(export / spec['file']))
        metadata['residual_head'] = spec
    metadata['residual_training'] = {'source_checkpoint_sha256': report['source_model_sha256'],
                                     'selection': report['selection'], 'encoder_frozen': True, 'joy_frozen': True,
                                     'loss': 'unweighted BCE plus 0.01 residual L2; AdamW lr=.001 decay=.05'}
    metadata['experiment'] = 'frozen-distilbert-nonjoy-residual-v1'
    report['candidate_validation'] = multilabel_metrics(targets['validation'], selected_probabilities, SIX_LABELS)
    (export / 'milestone2.json').write_text(json.dumps(metadata, indent=2))
    (out / 'validation_comparison.json').write_text(json.dumps(report, indent=2))
    print('VALIDATION BASE:', report['base_validation']['macro_f1'],
          'CANDIDATE:', report['candidate_validation']['macro_f1'], flush=True)
    print('Export:', export, flush=True)


if __name__ == '__main__':
    main()
