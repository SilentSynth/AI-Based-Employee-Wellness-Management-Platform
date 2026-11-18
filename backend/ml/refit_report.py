"""Report a frozen non-Joy refit against its parent on identical test examples."""
import argparse
import json
from pathlib import Path

import numpy as np

from ml.metrics import multilabel_metrics
from ml.data import file_hash
from app.nlp.residual_head import checkpoint_hash
from ml.thresholds import load_cache


def compare(baseline, candidate, model_metadata):
    if model_metadata['parent_checkpoint_sha256'] != baseline['metadata']['checkpoint_sha256']:
        raise ValueError('Baseline is not the parent of this candidate')
    if baseline['metadata']['data_sha256'] != candidate['metadata']['data_sha256']:
        raise ValueError('Test data differs')
    for key in ['labels', 'text_hashes', 'truth']:
        if not np.array_equal(baseline[key], candidate[key]):
            raise ValueError(f'Paired evaluation differs: {key}')
    labels = baseline['labels'].tolist()
    return {name: multilabel_metrics(cache['truth'], cache['probabilities'], labels)
            for name, cache in [('baseline', baseline), ('candidate', candidate)]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline', required=True)
    p.add_argument('--candidate', required=True)
    p.add_argument('--model', required=True)
    p.add_argument('--output', required=True)
    args = p.parse_args()
    baseline = load_cache(args.baseline, 'test')
    candidate = load_cache(args.candidate, 'test')
    metadata = json.loads((Path(args.model) / 'milestone2.json').read_text())
    if candidate['metadata']['checkpoint_sha256'] != checkpoint_hash(args.model, metadata):
        raise ValueError('Candidate cache does not match the exported model weights')
    results = compare(baseline, candidate, metadata)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'paired_test_comparison.json').write_text(json.dumps(results, indent=2))
    text = '# Non-Joy head refit: descriptive held-out comparison\n\n'
    text += 'Model and thresholds frozen using validation before this evaluation. Test previously inspected in earlier work.\n\n'
    text += '| Category | Baseline F1 | Candidate F1 | Change (percentage points) |\n|---|---:|---:|---:|\n'
    labels = baseline['labels'].tolist()
    for label in labels:
        before, after = [results[n]['per_class'][label]['f1'] for n in ['baseline', 'candidate']]
        text += f'| {label} | {before:.4f} | {after:.4f} | {(after-before)*100:+.2f} |\n'
    for metric in ['macro_f1', 'micro_f1', 'weighted_f1']:
        before, after = [results[n][metric] for n in ['baseline', 'candidate']]
        text += f'| **{metric}** | **{before:.4f}** | **{after:.4f}** | **{(after-before)*100:+.2f}** |\n'
    text += '\nJoy weights and bias are unchanged. Changes to other heads/decision thresholds need not improve every test category. '
    text += 'Scores are uncalibrated decision scores. No new labels or test-dependent tuning.\n'
    (out / 'paired_test_comparison.md').write_text(text, encoding='utf-8')
    print(text)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(labels))
    for name, offset, color in [('baseline', -.18, '#8a94a6'), ('candidate', .18, '#4263eb')]:
        values = [results[name]['per_class'][l]['f1'] for l in labels]
        bars = ax.bar(x + offset, values, .36, color=color, label=name)
        ax.bar_label(bars, fmt='%.3f', padding=3, fontsize=9)
    ax.set(xticks=x, xticklabels=labels, ylim=(0, 1), ylabel='F1', title='DistilBERT: frozen non-Joy head experiment')
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / 'paired_test_f1.png', dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    main()
