"""Reproducible synthetic examples, for demonstration/throughput only; no accuracy labels."""
import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
folder = root / 'examples'; folder.mkdir(exist_ok=True)
texts = [
    'I appreciate the progress our team made today and look forward to the next step.',
    'I feel worried about the deadline and frustrated by the delay.',
    'The meeting starts at ten in conference room three.',
    'I miss my friend and feel sad that we have not spoken recently.',
    'I am pleased with the result, although the next task makes me nervous.',
    'The workspace conditions concern me and I would like to raise the issue respectfully.',
    'Today was difficult, but I hope tomorrow will be more manageable.',
    'I am relieved that the task is finished and grateful for the help I received.',
]
with (folder / 'demo_entries.csv').open('w', encoding='utf-8', newline='') as handle:
    writer = csv.writer(handle); writer.writerow(['text']); writer.writerows([[text] for text in texts])
with (folder / 'benchmark_500.jsonl').open('w', encoding='utf-8') as handle:
    for i in range(500):
        handle.write(json.dumps({'id':i+1, 'text':f'Synthetic reflection {i+1:04d}. ' + texts[i % len(texts)]}) + '\n')
print('Created eight demo inputs and 500 distinct synthetic benchmark inputs. Not training/test/pilot data.')
