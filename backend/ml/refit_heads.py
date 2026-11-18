"""Offline CPU experiment: fit non-Joy heads on frozen trained DistilBERT features.

No external models, generated labels, relabeling, or test-driven selection.
The encoder/pre-classifier and Joy head remain byte-for-byte unchanged.
"""
import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.metrics import f1_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from app.nlp.preprocessor import preprocessor
from app.nlp.taxonomy import SIX_LABELS, artifact_labels
from ml.data import assert_disjoint, file_hash, fingerprint, read_rows
from ml.metrics import multilabel_metrics
from ml.thresholds import load_cache


def select_head(truth, candidates, minimum_gain=.005):
    """Candidates and thresholds see validation only; baseline wins small gains/ties."""
    baseline = candidates[0]
    baseline_score = f1_score(truth, baseline['probabilities'] >= .5, zero_division=0)
    best = dict(index=0, threshold=.5, f1=float(baseline_score), name=baseline['name'])
    grid = np.unique(np.append(np.arange(.10, .901, .025), .5))
    for index, candidate in enumerate(candidates):
        for threshold in sorted(grid, key=lambda v: abs(v - .5)):
            score = f1_score(truth, candidate['probabilities'] >= threshold, zero_division=0)
            if score > best['f1'] + 1e-10:
                best = dict(index=index, threshold=float(threshold), f1=float(score), name=candidate['name'])
    if best['f1'] < baseline_score + minimum_gain:
        best = dict(index=0, threshold=.5, f1=float(baseline_score), name=baseline['name'])
    return best


def features(model, tokenizer, rows, metadata, folder, split, model_hash, batch_size):
    """Cache final classifier input; bucket by length without changing row order."""
    stamp = {'checkpoint_sha256': model_hash, 'rows_sha256': hashlib.sha256(
        json.dumps(rows, ensure_ascii=False).encode()).hexdigest(), 'max_length': metadata['max_length']}
    cache = folder / f'{split}_features.npy'
    stamp_path = folder / f'{split}_features.json'
    if cache.is_file() and stamp_path.is_file() and json.loads(stamp_path.read_text()) == stamp:
        print('Reusing features:', split, flush=True)
        return np.load(cache, mmap_mode='r')
    encoded = tokenizer([preprocessor.clean_text(r['text']) for r in rows],
                        truncation=True, max_length=metadata['max_length'], padding=False)
    order = np.argsort([len(x) for x in encoded['input_ids']], kind='stable')
    result = np.lib.format.open_memmap(cache, mode='w+', dtype=np.float32,
                                      shape=(len(rows), model.classifier.in_features))
    started = time.monotonic()
    for batch_number, start in enumerate(range(0, len(order), batch_size)):
        indices = order[start:start + batch_size]
        tokens = tokenizer.pad([{k: encoded[k][int(i)] for k in encoded} for i in indices],
                               padding=True, return_tensors='pt')
        with torch.inference_mode():
            hidden = model.distilbert(**tokens).last_hidden_state[:, 0]
            # DistilBertForSequenceClassification: pre_classifier -> ReLU -> dropout -> classifier.
            # eval() makes dropout the identity, so these features reproduce original logits.
            projected = torch.relu(model.pre_classifier(hidden))
        result[indices] = projected.cpu().numpy()
        if batch_number % 10 == 0 or start + batch_size >= len(order):
            done = min(start + batch_size, len(order))
            elapsed = time.monotonic() - started
            print(f'{split} features {done}/{len(rows)}; elapsed {elapsed/60:.1f}m; '
                  f'estimated remaining {elapsed/max(done,1)*(len(rows)-done)/60:.1f}m', flush=True)
    result.flush()
    stamp_path.write_text(json.dumps(stamp), encoding='utf-8')
    return np.load(cache, mmap_mode='r')


def write_audit(rows, truth, probabilities, output):
    """Actual validation text for review only, never inserted in training."""
    with output.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['emotion', 'error', 'text', 'expected', 'predicted', 'score'])
        for i, label in enumerate(SIX_LABELS):
            if label == 'joy':
                continue
            for kind, mask in [('false_positive', (truth[:, i] == 0) & (probabilities[:, i] >= .5)),
                               ('false_negative', (truth[:, i] == 1) & (probabilities[:, i] < .5))]:
                indices = np.flatnonzero(mask)
                indices = sorted(indices, key=lambda j: -probabilities[j, i] if kind == 'false_positive' else probabilities[j, i])[:30]
                for j in indices:
                    writer.writerow([label, kind, rows[j]['text'], '|'.join(rows[j]['labels']),
                                     '|'.join(l for l, flag in zip(SIX_LABELS, probabilities[j] >= .5) if flag),
                                     float(probabilities[j, i])])


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--model', required=True)
    p.add_argument('--data', required=True)
    p.add_argument('--validation-cache', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--threads', type=int, default=4)
    p.add_argument('--batch-size', type=int, default=64)
    p.add_argument('--feature-cache', help='Reuse an earlier extraction folder with matching cache stamps')
    p.add_argument('--seed-candidate', help='Include an already frozen head-refit model, using validation only')
    p.add_argument('--svm-only', action='store_true', help='Test linear margin heads instead of repeating logistic fits')
    args = p.parse_args()
    torch.set_num_threads(args.threads)
    torch.manual_seed(42)
    root, data, out = Path(args.model), Path(args.data), Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    if (out / 'model/milestone2.json').exists():
        raise ValueError('Experiment already exported. Use a new output folder.')
    metadata = json.loads((root / 'milestone2.json').read_text())
    assert artifact_labels(metadata) == SIX_LABELS
    assert float(metadata['threshold']) == .5, 'This baseline protocol expects threshold 0.5'
    model_hash = file_hash(root / 'model.safetensors')
    splits = {s: read_rows(data / f'{s}.jsonl', SIX_LABELS) for s in ['train', 'validation']}
    assert_disjoint(splits)
    for s in splits:
        assert file_hash(data / f'{s}.jsonl') == metadata['data_hashes'][s]
    cache = load_cache(args.validation_cache, 'validation')
    assert cache['metadata']['checkpoint_sha256'] == model_hash
    assert cache['metadata']['data_sha256'] == metadata['data_hashes']['validation']
    assert cache['labels'].tolist() == SIX_LABELS
    assert cache['text_hashes'].tolist() == [fingerprint(r['text']) for r in splits['validation']]
    targets = {s: np.asarray([[int(l in r['labels']) for l in SIX_LABELS] for r in rows]) for s, rows in splits.items()}
    assert np.array_equal(targets['validation'], cache['truth'])
    baseline = cache['probabilities']
    write_audit(splits['validation'], targets['validation'], baseline, out / 'validation_errors_for_review.csv')
    audit = {'train_support': dict(zip(SIX_LABELS, targets['train'].sum(axis=0).tolist())),
             'validation_baseline': multilabel_metrics(targets['validation'], baseline, SIX_LABELS),
             'training_multilabel_rows': sum(len(r['labels']) > 1 for r in splits['train']),
             'protocol': 'Frozen encoder and Joy. Train only on original train; validation selects non-Joy heads and thresholds. '
                         'Previously inspected test is not a fresh blind benchmark. No label changes.'}
    (out / 'data_audit.json').write_text(json.dumps(audit, indent=2))
    print(json.dumps(audit['train_support']), flush=True)
    tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(root, local_files_only=True).eval()
    assert model.config.model_type == 'distilbert'
    feature_folder = Path(args.feature_cache) if args.feature_cache else out
    X = {'validation': features(model, tokenizer, splits['validation'], metadata, feature_folder,
                               'validation', model_hash, args.batch_size)}
    W = model.classifier.weight.detach().numpy().copy()
    B = model.classifier.bias.detach().numpy().copy()
    original_W, original_B = W.copy(), B.copy()
    reproduced = expit(np.asarray(X['validation']) @ W.T + B)
    assert np.max(np.abs(reproduced - baseline)) < 1e-4, 'Feature extraction differs from baseline model'
    X['train'] = features(model, tokenizer, splits['train'], metadata, feature_folder,
                          'train', model_hash, args.batch_size)
    seed_weights = None
    if args.seed_candidate:
        seed_root = Path(args.seed_candidate)
        seed_metadata = json.loads((seed_root / 'milestone2.json').read_text())
        assert seed_metadata['parent_checkpoint_sha256'] == model_hash
        assert seed_metadata['data_hashes'] == metadata['data_hashes']
        seed_model = AutoModelForSequenceClassification.from_pretrained(seed_root, local_files_only=True).eval()
        seed_weights = (seed_model.classifier.weight.detach().numpy().copy(),
                        seed_model.classifier.bias.detach().numpy().copy())
        assert np.array_equal(seed_weights[0][0], W[0]) and seed_weights[1][0] == B[0]
        del seed_model
    selected_probabilities = reproduced.copy()
    selections = {}
    for i, label in enumerate(SIX_LABELS):
        if label == 'joy':
            selections[label] = {'name': 'original_unchanged', 'threshold': .5}
            continue
        y = targets['train'][:, i]
        candidates = [{'name': 'original', 'probabilities': reproduced[:, i], 'weight': W[i].copy(), 'bias': float(B[i])}]
        if seed_weights is not None:
            sw, sb = seed_weights
            candidates.append({'name': 'previous_validation_candidate',
                               'probabilities': expit(np.asarray(X['validation']) @ sw[i] + sb[i]),
                               'weight': sw[i], 'bias': float(sb[i])})
        positive_weight = min(3., np.sqrt((len(y) - y.sum()) / y.sum()))
        for C in ([.001, .01, .1] if args.svm_only else [.01, .1, 1.]):
            for weighting, weights in [('unweighted', None), ('sqrt_balanced', {0: 1., 1: float(positive_weight)})]:
                estimator = (LinearSVC(C=C, class_weight=weights, dual=False, max_iter=2000,
                                       tol=1e-4, random_state=42) if args.svm_only else
                             LogisticRegression(C=C, class_weight=weights, solver='lbfgs',
                                                max_iter=400, tol=1e-4, random_state=42))
                estimator.fit(X['train'], y)
                probabilities = expit(estimator.decision_function(X['validation']))
                family = 'svm' if args.svm_only else 'logistic'
                candidates.append({'name': f'{family}-C={C}-{weighting}', 'probabilities': probabilities,
                                   'weight': estimator.coef_[0], 'bias': float(estimator.intercept_[0])})
        chosen = select_head(targets['validation'][:, i], candidates)
        head = candidates[chosen['index']]
        W[i] = head['weight']
        # Fold the validation threshold into classifier bias; keeps existing scalar-.5 deployment API.
        # Output scores remain uncalibrated and are explicitly described as decision scores.
        B[i] = head['bias'] - logit(chosen['threshold'])
        selected_probabilities[:, i] = expit(np.asarray(X['validation']) @ W[i] + B[i])
        selections[label] = chosen
        print(label, json.dumps(chosen), flush=True)
    assert np.array_equal(W[0], original_W[0]) and B[0] == original_B[0]
    candidate_metrics = multilabel_metrics(targets['validation'], selected_probabilities, SIX_LABELS)
    report = {'baseline': audit['validation_baseline'], 'candidate': candidate_metrics, 'selection': selections,
              'test_used_for_selection': False, 'warning': 'Validation gains are selection estimates, not test gains.'}
    (out / 'validation_comparison.json').write_text(json.dumps(report, indent=2))
    export = out / 'model'
    export.mkdir(exist_ok=True)
    with torch.no_grad():
        model.classifier.weight.copy_(torch.from_numpy(W))
        model.classifier.bias.copy_(torch.from_numpy(B))
    model.save_pretrained(export, safe_serialization=True)
    tokenizer.save_pretrained(export)
    metadata.update(experiment='frozen-distilbert-nonjoy-head-refit-v1', threshold=.5,
                    parent_checkpoint_sha256=model_hash, head_selection=selections,
                    threshold_protocol='Validation thresholds folded into classifier biases. Scores are uncalibrated decision scores.',
                    frozen_joy=True, frozen_encoder=True)
    metadata['head_family_experiment'] = 'linear_margin' if args.svm_only else 'logistic'
    if args.seed_candidate:
        metadata['seed_candidate_sha256'] = file_hash(Path(args.seed_candidate) / 'model.safetensors')
    (export / 'milestone2.json').write_text(json.dumps(metadata, indent=2))
    baseline_f1 = audit['validation_baseline']['macro_f1']
    print(f'VALIDATION baseline={baseline_f1:.6f}; candidate={candidate_metrics["macro_f1"]:.6f}', flush=True)
    print('Export:', export, flush=True)


if __name__ == '__main__':
    main()
