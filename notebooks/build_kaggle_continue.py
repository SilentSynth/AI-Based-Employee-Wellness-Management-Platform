"""Adapt the verified Colab continuation workflow to Kaggle dataset inputs."""
import ast
import json
from pathlib import Path

root=Path(__file__).resolve().parents[1]
notebook=json.loads((root/'notebooks/MoodMentor_GPU_Continue.ipynb').read_text(encoding='utf-8'))
notebook['cells'][0]['source']=['''# MoodMentor: Kaggle GPU encoder continuation
Six independent labels, DistilBERT only. Continues the existing encoder with validation-only model/threshold selection. **85% macro F1 is not guaranteed.**

1. Upload `moodmentor-gpu-ready.zip` as a **private Kaggle dataset**. Reuse the existing 239 MB bundle; do not upload the notebook as training data.
2. Import this notebook into Kaggle. Attach that dataset using **Add Input** (sometimes labelled Add Data).
3. In notebook Settings/Session options, select an available **GPU** and enable **Internet** for package installation. If GPU is disabled, complete account verification or check your quota. Availability is not guaranteed.
4. Run the first code cell to verify allocation, then run the rest in order. **No Google Drive, Colab uploads, or model downloads are used.**
5. Download `moodmentor-gpu-final.zip` from the notebook Output/Files area when complete. `/kaggle/working` is temporary during an interactive session; retain outputs in a saved notebook version or download them before ending the session.

The bundle contains the original model, source and prepared data. The notebook handles both Kaggle's automatically extracted dataset and a retained ZIP. It uses one visible GPU to preserve the effective batch size, including on a T4 x2 runtime.

Existing test results have already been inspected in earlier project work. New comparisons are descriptive, not a fresh blind benchmark. Experimental clause inference is excluded from this training benchmark and must be revalidated for a new checkpoint.
''']
hardware='''from pathlib import Path
from datetime import datetime
import os, sys, json, subprocess, shutil, zipfile
os.environ['CUDA_VISIBLE_DEVICES']='0'  # Keep effective batch size comparable across GPU options.
import torch
assert Path('/kaggle/input').exists(), 'Run this notebook in Kaggle, with the training dataset attached.'
assert torch.cuda.is_available(), 'No GPU allocated. Enable a GPU in notebook Settings before continuing.'
RUN=Path('/kaggle/working')/('MoodMentor-Kaggle-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
RUN.mkdir(parents=True,exist_ok=False)
(RUN/'hardware.json').write_text(json.dumps({'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__},indent=2))
print('GPU:',torch.cuda.get_device_name(0),'| Output folder:',RUN)
'''
original_setup=''.join(notebook['cells'][2]['source'])
tail=original_setup[original_setup.index("BACKEND = SOURCE/'backend'"):]
tail=tail.replace("# Reuse Colab's GPU-enabled torch rather than downloading/replacing its CUDA build.","# Reuse Kaggle's GPU-enabled torch; do not replace its CUDA build.")
tail=tail.replace("# Persist the parent/data before training so a lost runtime does not lose the starting point.\nshutil.copytree(SOURCE/'starter',RUN/'starter')", "# Kaggle dataset inputs remain separate from generated training outputs.")
setup='''# Kaggle commonly extracts uploaded dataset ZIPs automatically.
INPUT=Path('/kaggle/input')
roots=[p.parents[2] for p in INPUT.rglob('milestone2.json')
       if p.parent.name=='model' and p.parents[1].name=='starter'
       and (p.parents[2]/'backend/ml/train_improved.py').is_file()]
if len(roots)==1:
    SOURCE=roots[0]
else:
    archives=list(INPUT.rglob('moodmentor-gpu-ready*.zip'))
    assert len(archives)==1, 'Attach exactly one moodmentor-gpu-ready dataset using Add Input. No complete bundle found.'
    SOURCE=RUN/'source'
    SOURCE.mkdir()
    with zipfile.ZipFile(archives[0]) as archive:
        for item in archive.infolist():
            assert (SOURCE/item.filename).resolve().is_relative_to(SOURCE.resolve()), 'Unsafe ZIP path'
            assert (item.external_attr >> 16) & 0o170000 != 0o120000, 'ZIP symlink rejected'
        archive.extractall(SOURCE)
print('Found training bundle:',SOURCE)
'''+tail
notebook['cells'][1]['source']=hardware.splitlines(True)
notebook['cells'][2]['source']=setup.splitlines(True)
for cell in notebook['cells']:
    if cell['cell_type']!='code': continue
    source=''.join(cell['source'])
    source=source.replace("    if not USE_DRIVE:\n        files.download(backup)",
                          "    print('Checkpoint backup available in notebook outputs:',backup)")
    source=source.replace("files.download(archive)","print('Download this ZIP from the Kaggle Output/Files panel:',archive)")
    ast.parse(source)
    assert 'google.colab' not in source and 'files.download' not in source and 'USE_DRIVE' not in source
    cell['source']=source.splitlines(True)
    cell['execution_count']=None
    cell['outputs']=[]
notebook['metadata']['kaggle']={'language':'python','isInternetEnabled':True,'isGpuEnabled':True}
target=root/'notebooks/MoodMentor_GPU_Continue_Kaggle.ipynb'
target.write_text(json.dumps(notebook,indent=1),encoding='utf-8')
print(target)
