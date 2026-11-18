"""Build the deadline notebook without requiring nbformat."""
import ast
import json
from pathlib import Path

cells = []
def md(text):
    cells.append(dict(cell_type="markdown", metadata={}, source=text.splitlines(True)))
def code(text):
    ast.parse(text)
    cells.append(dict(cell_type="code", metadata={}, execution_count=None, outputs=[], source=text.splitlines(True)))

md("""# MoodMentor: six-category DistilBERT, CPU-compatible finalisation
Run in order. No reviewer CSVs or identifiers. Supports Joy, Sadness, Anger, Fear, Disgust, Neutral, independently (any combination).

**This notebook does not guarantee 90% macro F1 or completion within two hours.** The measured previous result was about 66% macro F1. Reusing your existing trained six-output checkpoint is the recommended deadline route. CPU evaluation needs no GPU; fresh CPU fine-tuning may be much slower and worse. Download and evaluation time depend on hardware/network.

Upload the source ZIP from your project, then an existing trained model ZIP if this runtime has no model. The notebook preserves the same taxonomy, hard examples and split assignments. The resulting score is for the reduced, deduplicated taxonomy, not the original 28-label benchmark. Previously inspected test data is not a new blind benchmark.
""")
code('''from pathlib import Path
import os, sys, json, subprocess, zipfile, shutil, time
from datetime import datetime
IN_COLAB = 'google.colab' in sys.modules
PROJECT = next((p for p in [Path.cwd(), *Path.cwd().parents]
                if (p / 'backend/ml/prepare.py').is_file()), None)
ROOT = Path('/content') if IN_COLAB else PROJECT or Path.cwd()
# Local runs reuse installed dependencies and prepared data where available.
INSTALL_DEPENDENCIES = IN_COLAB
LOCAL_DATA_DIR = ''  # Optional existing folder containing train/validation/test.jsonl + manifest.json
RUN = ROOT / ('MoodMentor-Finalise-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
RUN.mkdir(exist_ok=False)
def safe_extract(archive, target):
    target = Path(target).resolve()
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            destination = (target / item.filename).resolve()
            if not destination.is_relative_to(target) or (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Unsafe archive entry')
        z.extractall(target)
def upload():
    if IN_COLAB:
        from google.colab import files
        return files.upload()
    path = Path(input('Paste the full ZIP file path (no upload needed): ').strip().strip(chr(34))).expanduser()
    if not path.is_file() or path.suffix.lower() != '.zip':
        raise FileNotFoundError(f'ZIP file not found: {path}')
    return {str(path): None}
sources = list(ROOT.glob('moodmentor-source/backend/ml/prepare.py'))
if PROJECT is not None:
    BACKEND = PROJECT / 'backend'
elif sources:
    BACKEND = sources[0].parents[1]
else:
    print('Upload moodmentor-colab-source.zip, NOT this notebook or training-review.zip')
    uploaded = upload()
    archives = [p for p in uploaded if p.endswith('.zip') and 'source' in p]
    if len(archives) != 1:
        raise ValueError('Expected exactly one source ZIP')
    safe_extract(archives[0], RUN / 'source')
    BACKEND = RUN / 'source/backend'
assert (BACKEND / 'ml/prepare.py').is_file(), 'Source ZIP is missing backend/ml/prepare.py'
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
if INSTALL_DEPENDENCIES:
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-r', str(BACKEND / 'requirements-eval.txt')], check=True)
else:
    import importlib.util
    missing = [name for name in ['torch', 'transformers', 'datasets', 'sklearn', 'matplotlib', 'pypdf', 'sqlalchemy', 'pydantic_settings']
               if importlib.util.find_spec(name) is None]
    if missing:
        raise RuntimeError('Missing packages: ' + ', '.join(missing) +
                           '. Set INSTALL_DEPENDENCIES=True in this cell and rerun once with internet. '
                           'Current Python: ' + sys.executable)
def run(*args):
    subprocess.run([sys.executable, *map(str, args)], cwd=BACKEND, check=True)
import torch
torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'
print('Device:', DEVICE, '| Run folder:', RUN)
''')
md("""## Choose an existing checkpoint, or explicitly train a fresh one
Default: reuse an existing model. If prompted, upload one of your `moodmentor-...-workplace6.zip` files, preferably balanced-lr2e5. Set `TRAIN_NEW=True` only if intentionally starting over. New training has a 65-minute training-loop budget; setup, validation and export are additional. An interrupted or undertrained model may perform poorly. CPU uses full fine-tuning too, so far fewer steps may fit.
""")
code('''TRAIN_NEW = False
TRAINING_MINUTES = 65
MODEL = None
if not TRAIN_NEW:
    candidates = []
    metadata_paths = list(ROOT.glob('MoodMentor-*/artifacts/**/milestone2.json'))
    metadata_paths += list((BACKEND / 'artifacts').rglob('milestone2.json'))
    for meta_path in metadata_paths:
        metadata = json.loads(meta_path.read_text())
        if metadata.get('taxonomy') == 'workplace6' and 'distilbert' in metadata.get('base_model', '').lower():
            candidates.append(meta_path.parent)
    preferred = [p for p in candidates if p.name == 'balanced-lr2e5']
    if preferred or len(candidates) == 1:
        MODEL = (preferred or candidates)[-1]
    else:
        print('Upload ONE trained six-category DistilBERT model ZIP.')
        uploaded = upload()
        archives = [p for p in uploaded if p.endswith('.zip')]
        if len(archives) != 1:
            raise ValueError('Upload exactly one model ZIP')
        safe_extract(archives[0], RUN / 'uploaded-model')
        matches = list((RUN / 'uploaded-model').rglob('milestone2.json'))
        if len(matches) != 1:
            raise ValueError('ZIP must contain exactly one trained model with milestone2.json')
        MODEL = matches[0].parent
    metadata = json.loads((MODEL / 'milestone2.json').read_text())
    from app.nlp.taxonomy import artifact_labels, SIX_LABELS
    assert artifact_labels(metadata) == SIX_LABELS
    assert 'distilbert' in metadata['base_model'].lower()
    print('Reusing trained checkpoint:', MODEL)
''')
md('## Prepare the identical six-category data; retain mixed labels and all difficulties')
code('''DATA = Path(LOCAL_DATA_DIR).expanduser().resolve() if LOCAL_DATA_DIR else RUN / 'data/goemotions'
if not LOCAL_DATA_DIR:
    for folder in [BACKEND / 'data/goemotions', ROOT / 'data/goemotions']:
        if (folder / 'manifest.json').is_file():
            manifest = json.loads((folder / 'manifest.json').read_text())
            if manifest.get('taxonomy') == 'workplace6':
                DATA = folder
                break
if not all((DATA / (name + '.jsonl')).is_file() for name in ['train', 'validation', 'test']):
    if LOCAL_DATA_DIR:
        raise FileNotFoundError('LOCAL_DATA_DIR needs train.jsonl, validation.jsonl and test.jsonl')
    print('No prepared local data found. Downloading GoEmotions requires internet once.')
    run('-m', 'ml.prepare', 'goemotions', '--taxonomy', 'workplace6', '--output', DATA)
from ml.data import file_hash
if MODEL is not None:
    metadata = json.loads((MODEL / 'milestone2.json').read_text())
    for split in ['train', 'validation', 'test']:
        # Restore Colab LF bytes only when that exactly reproduces the recorded hash.
        import hashlib
        split_path = DATA / (split + '.jsonl')
        expected = metadata['data_hashes'][split]
        if file_hash(split_path) != expected:
            lf_bytes = split_path.read_bytes().replace(b'\\r\\n', b'\\n')
            if hashlib.sha256(lf_bytes).hexdigest() == expected:
                split_path.write_bytes(lf_bytes)
                print('Restored matching LF line endings:', split)
        assert file_hash(DATA / (split + '.jsonl')) == metadata['data_hashes'][split], (
            'Different data revision/preprocessing. Use the original run data instead; do not silently change splits.')
print(json.loads((DATA / 'manifest.json').read_text())['per_class_support'])
''')
md('## Optional bounded training (automatically skipped when reusing a model)')
code('''if TRAIN_NEW:
    MODEL = RUN / 'artifacts/distilbert-six'
    launcher = RUN / 'bounded_train.py'
    launcher.write_text("""import time, runpy
from transformers import Trainer, TrainerCallback
class Budget(TrainerCallback):
    def on_train_begin(self, args, state, control, **kwargs):
        self.start = time.monotonic()
    def on_step_end(self, args, state, control, **kwargs):
        if time.monotonic() - self.start >= """ + str(TRAINING_MINUTES * 60) + """:
            control.should_training_stop = True
            control.should_save = True
            control.should_evaluate = True
        return control
original = Trainer.__init__
def init(self, *args, **kwargs):
    original(self, *args, **kwargs)
    self.add_callback(Budget())
Trainer.__init__ = init
runpy.run_module('ml.train_improved', run_name='__main__')
""")
    os.environ['PYTHONPATH'] = str(BACKEND)
    run(launcher, '--architecture', 'distilbert', '--taxonomy', 'workplace6',
        '--data', DATA, '--output', MODEL, '--epochs', 6, '--batch-size', 8 if DEVICE == 'cuda' else 4,
        '--gradient-accumulation', 2 if DEVICE == 'cuda' else 4,
        '--learning-rate', '2e-5', '--weight-cap', 3, '--weight-power', '.5',
        '--mixed-precision', 'fp16' if DEVICE == 'cuda' else 'no', '--patience', 2)
else:
    print('Training skipped: preserve the already trained checkpoint and deadline.')
''')
md('## Validation thresholds: select the deployable scalar using validation only\nExisting matching prediction caches are reused to avoid slow CPU inference. No test score selects the model or deployment threshold.')
code('''from ml.thresholds import load_cache, fit_from_cache
REPORTS = RUN / 'reports'
def predictions(split):
    from app.nlp.residual_head import checkpoint_hash
    digest = checkpoint_hash(MODEL, json.loads((MODEL / 'milestone2.json').read_text()))
    for p in ROOT.glob('MoodMentor-*/reports/**/predictions.npz'):
        if RUN in p.parents:
            continue
        try:
            c = load_cache(p, split)
            if c['metadata']['checkpoint_sha256'] == digest and c['metadata']['data_sha256'] == file_hash(DATA / (split + '.jsonl')):
                print('Reusing matching', split, 'cache:', p)
                return p
        except (ValueError, KeyError):
            pass
    folder = REPORTS / split
    run('-m', 'ml.evaluate', '--model', MODEL, '--data', DATA / (split + '.jsonl'),
        '--dataset', 'goemotions', '--split', split, '--output', folder,
        '--save-predictions', '--device', DEVICE)
    return folder / 'predictions.npz'
VALIDATION = predictions('validation')
TUNING = fit_from_cache(load_cache(VALIDATION, 'validation'))
DEPLOYMENT_THRESHOLD = TUNING['global']
print('Frozen deployment threshold:', DEPLOYMENT_THRESHOLD)
TEST = predictions('test')
run('-m', 'ml.thresholds', '--validation', VALIDATION, '--test', TEST, '--output', REPORTS / 'threshold-analysis')
''')
md('## Export the actual result and a project-compatible model\nThe deployment uses the global threshold selected above, even if another method has a higher test score. The report states whether 90% was reached. No score is substituted or inflated.')
code('''from IPython.display import display, Image, FileLink, Markdown
ANALYSIS = REPORTS / 'threshold-analysis'
metrics = json.loads((ANALYSIS / 'test_metrics.json').read_text())['results']['global_tuned']
print('ACTUAL TEST MACRO F1:', f"{metrics['macro_f1']:.2%}")
print('90% target achieved:', metrics['macro_f1'] >= .90)
display(Markdown((ANALYSIS / 'comparison.md').read_text()))
display(Image(filename=str(ANALYSIS / 'per_emotion_f1.png')))
EXPORT = RUN / 'deployment/distilbert-six'
shutil.copytree(MODEL, EXPORT, ignore=shutil.ignore_patterns('checkpoint-*', 'optimizer.pt', 'scheduler.pt'))
metadata = json.loads((EXPORT / 'milestone2.json').read_text())
metadata['threshold'] = float(DEPLOYMENT_THRESHOLD)
metadata['threshold_selection'] = 'Global threshold selected using validation only; test descriptive and previously inspected.'
(EXPORT / 'milestone2.json').write_text(json.dumps(metadata, indent=2))
shutil.copytree(REPORTS, RUN / 'deployment/reports')
(RUN / 'deployment/INTEGRATION.txt').write_text(
    'Extract distilbert-six into backend/artifacts. Set EMOTION_MODEL_PATH to its absolute path in backend/.env. '
    'Install backend/requirements-ml.txt using the backend virtual environment and restart the backend. '
    'Use authenticated /api/v1/emotions/status and /api/v1/emotions/analyze. '
    'The six independent sigmoid outputs preserve multiple emotions. '
    'Macro F1=' + str(metrics['macro_f1']) + '; not a medical diagnosis. No 90% guarantee.\\n')
# Prove this exact export loads through the real project engine, on CPU.
os.environ['EMOTION_MODEL_PATH'] = str(EXPORT)
from app.nlp.emotion_engine import EmotionEngine
engine = EmotionEngine()
display(engine.predict('I am proud of our achievement, but worried about what comes next.'))
archive = shutil.make_archive(str(RUN / 'moodmentor-six-final'), 'zip', RUN / 'deployment')
display(FileLink(archive))
print('Download manually from Colab Files if your browser blocks the automatic download:', archive)
try:
    from google.colab import files
    files.download(archive)
except ImportError:
    pass
''')
md('''## Integrate locally
Extract `moodmentor-six-final.zip`. Copy its `distilbert-six` directory into the project’s `backend/artifacts/` directory. In `backend/.env`, set `EMOTION_MODEL_PATH` to that folder's absolute path. Install `requirements-ml.txt` using your backend virtual environment, then restart the backend. Your existing Analyze Text screen uses this engine; no frontend rewrite is required.

Keep `reports/` for your presentation. Describe the selected six-category mapping and actual macro/micro/weighted F1. A score below 90% means the target was not reached; it is not a software failure. CPU support does not imply fast training. Sources: [DistilBERT](https://huggingface.co/docs/transformers/model_doc/distilbert), [GoEmotions](https://huggingface.co/datasets/google-research-datasets/go_emotions).
''')

notebook = dict(cells=cells, metadata={"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python", "version": "3.11"}}, nbformat=4, nbformat_minor=5)
for i, cell in enumerate(cells):
    cell['id'] = f'finalise-{i:02}'
target = Path(__file__).with_name('MoodMentor_Six_CPU_Finalise.ipynb')
target.write_text(json.dumps(notebook, indent=1), encoding='utf-8')
print(target)
