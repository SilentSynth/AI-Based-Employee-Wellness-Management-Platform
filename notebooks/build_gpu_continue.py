"""Build a one-upload GPU continuation notebook and its offline model/data bundle."""
import ast
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cells = []
def md(s):
    cells.append(dict(cell_type='markdown',metadata={},source=s.splitlines(True)))
def code(s):
    ast.parse(s)
    cells.append(dict(cell_type='code',metadata={},source=s.splitlines(True),execution_count=None,outputs=[]))

md('''# MoodMentor: GPU encoder continuation
Six independent labels: Joy, Sadness, Anger, Fear, Disgust, Neutral. DistilBERT only. Existing GoEmotions splits are preserved; no synthetic labels or test-driven selection. **85% macro F1 is a target, not a promised result.**

1. Runtime → Change runtime type → GPU (T4 is sufficient to attempt this).
2. Run the hardware cell first. If no GPU is allocated, stop before uploading/installing.
3. Upload exactly one **moodmentor-gpu-ready.zip**, not this notebook or training-review.zip.
4. Run the remaining cells in order. Two continuation experiments train all encoder layers with a smaller learning rate and early stopping. GPU speed and stopping determine runtime.

This starts from your original trained checkpoint. Experimental clause/residual inference is excluded from this benchmark. Previous experiments found later-epoch overfitting, so more epochs alone are not the proposed solution. The existing test has already been inspected; report new comparisons as descriptive, and use a new independent evaluation set for a fresh benchmark claim.
''')
code('''from pathlib import Path
from datetime import datetime
import os, sys, json, subprocess, shutil, zipfile
import torch
assert torch.cuda.is_available(), 'No GPU allocated. Select a GPU runtime before continuing.'
USE_DRIVE = True  # Set False to keep temporary files only; download backups before disconnecting.
if USE_DRIVE:
    from google.colab import drive
    drive.mount('/content/drive')
    RUN = Path('/content/drive/MyDrive/MoodMentor-GPU-Continue-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
else:
    RUN = Path('/content/MoodMentor-GPU-Continue-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
RUN.mkdir(parents=True, exist_ok=False)
(RUN/'hardware.json').write_text(json.dumps({'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__},indent=2))
print('GPU:', torch.cuda.get_device_name(0), '| Persistent run folder:', RUN)
''')
code('''from google.colab import files
print('Upload moodmentor-gpu-ready.zip (one ZIP containing source, existing model and data).')
uploaded = files.upload()
archives = [name for name in uploaded if name.endswith('.zip') and 'gpu-ready' in name]
assert len(archives)==1, 'Upload exactly one moodmentor-gpu-ready.zip'
SOURCE = Path('/content') / ('moodmentor-gpu-source-' + datetime.now().strftime('%H%M%S'))
SOURCE.mkdir()
with zipfile.ZipFile(archives[0]) as archive:
    for item in archive.infolist():
        assert (SOURCE/item.filename).resolve().is_relative_to(SOURCE.resolve()), 'Unsafe ZIP path'
        assert (item.external_attr >> 16) & 0o170000 != 0o120000, 'ZIP symlink rejected'
    archive.extractall(SOURCE)
del uploaded
BACKEND = SOURCE/'backend'
DATA = SOURCE/'starter/data'
PARENT = SOURCE/'starter/model'
os.chdir(BACKEND)
sys.path.insert(0,str(BACKEND))
# Reuse Colab's GPU-enabled torch rather than downloading/replacing its CUDA build.
subprocess.run([sys.executable,'-m','pip','install','-q','transformers==4.51.3','datasets==3.5.0',
                'accelerate==1.6.0','scikit-learn==1.6.1','matplotlib>=3.9,<4','pypdf','pydantic-settings'],check=True)
def run(*args):
    subprocess.run([sys.executable,*map(str,args)],cwd=BACKEND,check=True)
from ml.data import file_hash, read_rows, assert_disjoint
from app.nlp.taxonomy import SIX_LABELS
metadata=json.loads((PARENT/'milestone2.json').read_text())
assert metadata['labels']==SIX_LABELS and not metadata.get('clause_evidence') and not metadata.get('residual_head')
for split in ['train','validation','test']:
    assert file_hash(DATA/(split+'.jsonl'))==metadata['data_hashes'][split], 'Original split differs'
assert_disjoint({s:read_rows(DATA/(s+'.jsonl'),SIX_LABELS) for s in ['train','validation','test']})
# Persist the parent/data before training so a lost runtime does not lose the starting point.
shutil.copytree(SOURCE/'starter',RUN/'starter')
print('Original six-label checkpoint and all split hashes verified.')
''')
md('''## Two continuation runs
Both start independently from the same original checkpoint; no model downloads. Full encoder training, lr=5e-6, at most 3 epochs, patience=1, effective batch size 16. Compare unweighted BCE and a milder square-root class weight capped at 2. These are new GPU experiments, not guaranteed improvements.
''')
code('''candidates=[{'name':'original','model':PARENT,'report':json.loads((SOURCE/'starter/baseline-validation/metrics.json').read_text()),
             'cache':SOURCE/'starter/baseline-validation/predictions.npz'}]
for name,power in [('continue-unweighted',0),('continue-mild-balanced',.5)]:
    model=RUN/'artifacts'/name
    run('-m','ml.train_improved','--architecture','distilbert','--taxonomy','workplace6',
        '--init-model',PARENT,'--data',DATA,'--output',model,'--epochs',3,'--patience',1,
        '--learning-rate','5e-6','--batch-size',8,'--gradient-accumulation',2,
        '--weight-cap',2,'--weight-power',power,'--warmup-ratio',.1,'--mixed-precision','fp16')
    report=RUN/'reports'/name/'validation'
    run('-m','ml.evaluate','--model',model,'--data',DATA/'validation.jsonl','--dataset','goemotions',
        '--split','validation','--output',report,'--save-predictions','--device','cuda','--target',.85)
    values=json.loads((report/'metrics.json').read_text())
    candidates.append({'name':name,'model':model,'report':values,'cache':report/'predictions.npz'})
    backup=shutil.make_archive(str(RUN/(name+'-backup')),'zip',model)
    print(name,'VALIDATION MACRO F1:',f"{values['macro_f1']:.2%}",'Backup:',backup)
    if not USE_DRIVE:
        files.download(backup)
''')
md('''## Freeze selection before test evaluation
Choose the best validation macro F1 at 0.5, including the original. Require at least 0.005 absolute improvement over the original and no more than 0.01 Joy F1 loss; otherwise retain the original. Select the deployment's global threshold using validation only. Do not choose another checkpoint or threshold based on test results.
''')
code('''from ml.thresholds import load_cache,fit_from_cache
base=candidates[0]
eligible=[base]+[c for c in candidates[1:] if c['report']['macro_f1']>=base['report']['macro_f1']+.005
                and c['report']['per_class']['joy']['f1']>=base['report']['per_class']['joy']['f1']-.01]
chosen=max(eligible,key=lambda c:c['report']['macro_f1'])
threshold=fit_from_cache(load_cache(chosen['cache'],'validation'))['global']
selection={'name':chosen['name'],'validation_macro_f1':chosen['report']['macro_f1'],
           'global_threshold':threshold,'minimum_validation_gain':.005,'test_used':False}
(RUN/'selection.json').write_text(json.dumps(selection,indent=2))
EXPORT=RUN/'deployment/distilbert-six'
shutil.copytree(chosen['model'],EXPORT,ignore=shutil.ignore_patterns('checkpoints','checkpoint-*','optimizer.pt','scheduler.pt'))
meta=json.loads((EXPORT/'milestone2.json').read_text())
meta['threshold']=float(threshold)
meta['threshold_protocol']='Global threshold frozen using validation before test. Existing test previously inspected.'
(EXPORT/'milestone2.json').write_text(json.dumps(meta,indent=2))
print('FROZEN SELECTION:',selection)
''')
code('''from IPython.display import display,FileLink
import pandas as pd
TEST=RUN/'reports/frozen-test'
run('-m','ml.evaluate','--model',EXPORT,'--data',DATA/'test.jsonl','--dataset','goemotions',
    '--split','test','--output',TEST,'--save-predictions','--device','cuda','--target',.85)
metrics=json.loads((TEST/'metrics.json').read_text())
print('ACTUAL TEST MACRO F1:',f"{metrics['macro_f1']:.2%}")
print('85% target achieved:',metrics['macro_f1']>=.85)
display(pd.DataFrame(metrics['per_class']).T[['precision','recall','f1','support']])
shutil.copytree(TEST,RUN/'deployment/reports')
shutil.copy2(RUN/'selection.json',RUN/'deployment/selection.json')
(RUN/'deployment/INTEGRATION.txt').write_text('Extract distilbert-six into backend/artifacts. Set EMOTION_MODEL_PATH in backend/.env to that folder and restart the backend. This is the standard full-text model; clause inference must be separately validated for a newly trained checkpoint.')
archive=shutil.make_archive(str(RUN/'moodmentor-gpu-final'),'zip',RUN/'deployment')
display(FileLink(archive)); print('Saved package:',archive)
files.download(archive)
''')
for i,c in enumerate(cells): c['id']=f'continue-{i:02}'
notebook={'cells':cells,'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'}},'nbformat':4,'nbformat_minor':5}
path=ROOT/'notebooks/MoodMentor_GPU_Continue.ipynb'
path.write_text(json.dumps(notebook,indent=1),encoding='utf-8')
backend=ROOT/'backend'
starter=ROOT/'MoodMentor-Finalise-20261106-122123'
bundle=backend/'artifacts/moodmentor-gpu-ready.zip'
with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
    for folder in ['app','ml']:
        for p in (backend/folder).rglob('*.py'): z.write(p,'backend/'+p.relative_to(backend).as_posix())
    for p in (backend/'artifacts/distilbert-workplace6-stable').iterdir():
        if p.is_file() and p.name not in {'training_args.bin'}: z.write(p,'starter/model/'+p.name)
    for p in (starter/'data/goemotions').glob('*.json*'): z.write(p,'starter/data/'+p.name)
    for name in ['metrics.json','predictions.npz']:
        z.write(starter/'reports/validation'/name,'starter/baseline-validation/'+name)
print(path)
print(bundle,round(bundle.stat().st_size/1024**2,1),'MiB')
