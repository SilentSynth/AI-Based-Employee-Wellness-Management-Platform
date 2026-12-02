import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter

from . import MoodMentor, __version__


def read_texts(path, column='text'):
    path = Path(path)
    if path.suffix.lower() == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            if column not in (reader.fieldnames or []):
                raise ValueError(f'CSV needs a {column!r} column')
            return [row[column] for row in reader]
    if path.suffix.lower() in {'.jsonl', '.ndjson'}:
        rows = [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        if any(not isinstance(row, dict) or not isinstance(row.get(column), str) for row in rows):
            raise ValueError(f'Each JSONL object needs a string {column!r} field')
        return [row[column] for row in rows]
    raise ValueError('Use a CSV or JSONL input file; one entry per row')


def write_json(path, value):
    text = json.dumps(value, ensure_ascii=False, indent=2)
    if path:
        target = Path(path); target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
    else:
        print(text)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='moodmentor', description='Local sentiment, multi-label emotions and optional curated suggestions')
    parser.add_argument('--version', action='version', version=__version__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('setup', help='Explicitly download the VADER lexicon once')
    commands.add_parser('doctor', help='Check local data and optional ML dependencies without downloading')
    for name in ['analyze', 'batch', 'benchmark']:
        sub = commands.add_parser(name)
        sub.add_argument('--mode', choices=['vader', 'mixed'], default='vader')
        sub.add_argument('--model', help='Local trained artifact directory; required for mixed unless configured in the environment')
        sub.add_argument('--output')
        if name == 'analyze':
            sub.add_argument('--text', required=True)
        else:
            sub.add_argument('--input', required=True)
            sub.add_argument('--column', default='text')
            sub.add_argument('--batch-size', type=int, default=8, choices=range(1,33))
        if name == 'batch':
            sub.add_argument('--format', choices=['json', 'csv', 'pdf'], default='json')
        if name == 'benchmark':
            sub.add_argument('--expected-rows', type=int, default=500)
            sub.add_argument('--target-seconds', type=float, default=120)
    args = parser.parse_args(argv)
    try:
        if args.command == 'setup':
            import nltk
            if not nltk.download('vader_lexicon', quiet=True, raise_on_error=True):
                raise RuntimeError('VADER download failed')
            print('VADER lexicon ready. Mixed mode also needs the optional ML dependencies and a trained artifact.')
            return 0
        if args.command == 'doctor':
            import importlib.util
            import nltk
            try:
                nltk.data.find('sentiment/vader_lexicon.zip'); ready = True
            except LookupError:
                ready = False
            write_json(None, {'version':__version__, 'python':platform.python_version(), 'vader_lexicon':ready,
                              'torch_installed':importlib.util.find_spec('torch') is not None,
                              'transformers_installed':importlib.util.find_spec('transformers') is not None,
                              'model_environment_configured':bool(os.getenv('EMOTION_MODEL_PATH'))})
            return 0 if ready else 1
        started = perf_counter()
        texts = [args.text] if args.command == 'analyze' else read_texts(args.input, args.column)
        if not texts:
            raise ValueError('Input contains no entries')
        with MoodMentor(args.mode, args.model, batch_size=getattr(args, 'batch_size', 8)) as mentor:
            results = mentor.analyze_many(texts, getattr(args, 'batch_size', 8))
        elapsed = perf_counter() - started
        if args.command == 'benchmark':
            if args.expected_rows < 1 or args.target_seconds <= 0:
                raise ValueError('Expected rows and target seconds must be positive')
            complete = len(results) == len(texts) == args.expected_rows and all(
                'recommendations' in row and row.get('baseline') and (args.mode != 'mixed' or row.get('transformer')) for row in results)
            metadata = results[0].get('transformer') or {}
            report = {'timestamp_utc':datetime.now(timezone.utc).isoformat(), 'package_version':__version__,
                      'mode':args.mode, 'input_rows':len(texts), 'completed_rows':len(results), 'expected_rows':args.expected_rows,
                      'unique_texts':len(set(texts)), 'errors':0, 'duration_seconds':round(elapsed, 4),
                      'entries_per_second':round(len(results) / elapsed, 3), 'target_seconds':args.target_seconds,
                      'target_met':bool(complete and elapsed < args.target_seconds),
                      'input_sha256':hashlib.sha256(Path(args.input).read_bytes()).hexdigest(),
                      'input_lengths':{'min':min(map(len,texts)), 'max':max(map(len,texts))},
                      'model':metadata.get('model'), 'taxonomy':metadata.get('taxonomy'), 'threshold':metadata.get('threshold'),
                      'batch_size':args.batch_size, 'cpu_threads':os.getenv('EMOTION_CPU_THREADS','2'),
                      'platform':platform.platform(), 'processor':platform.processor(), 'python':platform.python_version(),
                      'measurement':'Cold CLI process: input reading, pipeline initialization/model loading, preprocessing, inference and suggestions. Report writing excluded. No result cache, database writes or pilot feedback.',
                      'scope':'This input file and local hardware only; batch throughput is distinct from HTTP p95.'}
            write_json(args.output, report)
            if args.output:
                print(json.dumps({'completed_rows':len(results), 'duration_seconds':report['duration_seconds'], 'target_met':report['target_met']}))
            return 0 if report['target_met'] else 1
        if args.command == 'batch' and args.format != 'json':
            if not args.output:
                raise ValueError('--output is required for CSV/PDF exports')
            from .exports import result_records, export_csv, export_pdf
            records = result_records(results)
            content = export_csv(records) if args.format == 'csv' else export_pdf(records)
            target = Path(args.output); target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(content)
        else:
            write_json(args.output, results[0] if args.command == 'analyze' else results)
        return 0
    except Exception as exc:
        print(f'moodmentor: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
