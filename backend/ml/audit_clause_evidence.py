"""Validation-only selection of model-based clause evidence. Test is not opened."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

from app.nlp.clause_evidence import split_clauses, model_probabilities, fuse_scores
from app.nlp.preprocessor import preprocessor
from app.nlp.residual_head import checkpoint_hash
from ml.data import read_rows, file_hash, fingerprint
from ml.metrics import multilabel_metrics
from ml.thresholds import load_cache


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--model', required=True)
    p.add_argument('--data', required=True)
    p.add_argument('--validation-cache', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--split', choices=['validation', 'test'], default='validation')
    p.add_argument('--policy', help='Frozen validation-selected policy JSON, required for test')
    args = p.parse_args()
    torch.set_num_threads(4)
    root, data, out = Path(args.model), Path(args.data), Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    metadata = json.loads((root / 'milestone2.json').read_text())
    assert not metadata.get('clause_evidence')
    if args.split == 'test' and not args.policy:
        p.error('Test evaluation requires an already frozen policy')
    cache = load_cache(args.validation_cache, args.split)
    assert checkpoint_hash(root, metadata) == cache['metadata']['checkpoint_sha256']
    assert file_hash(data) == cache['metadata']['data_sha256']
    labels = cache['labels'].tolist()
    rows = read_rows(data, labels)
    assert [fingerprint(r['text']) for r in rows] == cache['text_hashes'].tolist()
    clauses, owners = [], []
    for i, row in enumerate(rows):
        parts = split_clauses(preprocessor.clean_text(row['text']))
        clauses.extend(parts); owners.extend([i] * len(parts))
    print(f'{len(rows)} {args.split} texts; {len(clauses)} candidate clauses across {len(set(owners))} texts', flush=True)
    maximum = np.zeros_like(cache['probabilities'])
    cached = out / 'clause_probabilities.npz'
    if cached.exists():
        with np.load(cached, allow_pickle=False) as stored:
            assert str(stored['model_sha256'].item()) == checkpoint_hash(root, metadata)
            assert str(stored['data_sha256'].item()) == file_hash(data)
            maximum = stored['probabilities'].copy()
    else:
        tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(root, local_files_only=True).eval()
        order = np.argsort([len(c) for c in clauses], kind='stable')
        started = time.monotonic()
        for start in range(0, len(order), 32):
            ids = order[start:start+32]
            probs = model_probabilities(model, tokenizer, [clauses[i] for i in ids], metadata['max_length'])
            for index, values in zip(ids, probs):
                maximum[owners[index]] = np.maximum(maximum[owners[index]], values)
            if start % 320 == 0 or start+32 >= len(order):
                print(f'Clauses {min(start+32,len(order))}/{len(order)}; {(time.monotonic()-started)/60:.1f}m elapsed', flush=True)
        np.savez_compressed(cached, probabilities=maximum, model_sha256=checkpoint_hash(root,metadata), data_sha256=file_hash(data))
    baseline = multilabel_metrics(cache['truth'], cache['probabilities'], labels)
    if args.split == 'test':
        policy = json.loads(Path(args.policy).read_text())['policy']
        fused, mask = fuse_scores(cache['probabilities'], maximum, labels, .5, policy)
        candidate = multilabel_metrics(cache['truth'], fused, labels)
        mixed = cache['truth'][:, :5].sum(axis=1) >= 2
        report = {'baseline':baseline,'candidate':candidate,'policy':policy,'test_used_for_selection':False,
                  'mixed_subset_rows':int(mixed.sum()),
                  'mixed_subset_baseline':multilabel_metrics(cache['truth'][mixed],cache['probabilities'][mixed],labels),
                  'mixed_subset_candidate':multilabel_metrics(cache['truth'][mixed],fused[mixed],labels)}
        (out/'frozen_test_comparison.json').write_text(json.dumps(report,indent=2))
        print('FROZEN TEST', json.dumps({'macro_before':baseline['macro_f1'],'macro_after':candidate['macro_f1'],
               'mixed_micro_before':report['mixed_subset_baseline']['micro_f1'],
               'mixed_micro_after':report['mixed_subset_candidate']['micro_f1']}),flush=True)
        return
    comparisons = []
    for floor in [.2, .3, .4]:
        for threshold in [.75, .85, .9]:
            policy = {'version':1, 'full_text_floor':floor, 'clause_threshold':threshold, 'max_clauses':6}
            probabilities, mask = fuse_scores(cache['probabilities'], maximum, labels, .5, policy)
            metrics = multilabel_metrics(cache['truth'], probabilities, labels)
            comparisons.append({'policy':policy, 'metrics':metrics, 'additional_labels':int(mask.sum())})
            print(json.dumps({'policy':policy,'macro_f1':metrics['macro_f1'],'additional_labels':int(mask.sum())}),flush=True)
    # Validation-only gate: require an aggregate improvement and no material per-label regression.
    eligible = [c for c in comparisons if c['metrics']['macro_f1'] >= baseline['macro_f1'] + .001
                and all(c['metrics']['per_class'][l]['f1'] >= baseline['per_class'][l]['f1'] - .005 for l in labels)]
    winner = max(eligible, key=lambda c:(c['metrics']['macro_f1'], c['policy']['clause_threshold'],c['policy']['full_text_floor'])) if eligible else None
    report = {'baseline':baseline,'comparisons':comparisons,'selected':winner,'test_used':False,
              'selection_rule':'Validation macro F1 improves >=0.001; no class loses >0.005 F1. Test unopened.'}
    (out/'validation_comparison.json').write_text(json.dumps(report,indent=2))
    print('SELECTED', json.dumps(winner['policy'] if winner else None),flush=True)


if __name__ == '__main__':
    main()
