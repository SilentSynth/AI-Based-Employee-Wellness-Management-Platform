"""Assemble an explicit allowlist; never package private environment/data folders."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/milestone4'


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda:handle.read(8*1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model',required=True);args=parser.parse_args()
    model=Path(args.model).resolve()
    expected=json.loads((OUT/'evidence/batch-equivalence.json').read_text())['checkpoint_sha256']
    if digest(model/'model.safetensors')!=expected:raise RuntimeError('Model changed since equivalence verification')
    (OUT/'packages').mkdir(exist_ok=True)
    for name in ['moodmentor-1.0.0-py3-none-any.whl','moodmentor-1.0.0.tar.gz']:
        shutil.copy2(ROOT/'dist'/name,OUT/'packages'/name)
    docs=['MILESTONE_1_DOCUMENTATION.md','MILESTONE_2_DOCUMENTATION.md','MILESTONE_3_DOCUMENTATION.md','MILESTONE_4.md','DEPLOYMENT.md','API_REFERENCE.md','ARCHITECTURE.md','LIMITATIONS.md','MILESTONE_4_REVIEW.md']
    (OUT/'docs').mkdir(exist_ok=True)
    for name in docs:
        content=(ROOT/'docs'/name).read_text(encoding='utf-8')
        content=content.replace('../output/milestone4/','../')
        (OUT/'docs'/name).write_text(content,encoding='utf-8')
    (OUT/'documentation').mkdir(exist_ok=True)
    for path in (ROOT/'output/documentation').glob('MoodMentor_Milestone_*_Documentation.pdf'):
        shutil.copy2(path,OUT/'documentation'/path.name)
    roots=['backend/app','backend/moodmentor','backend/ml','backend/tests','backend/tools','frontend/src','frontend/public','tools','examples','.github','docs']
    files={ROOT/name for name in ['README.md','pyproject.toml','MANIFEST.in','.gitignore','backend/start.ps1','backend/.env.example','frontend/package.json','frontend/package-lock.json','frontend/next.config.js','frontend/next.config.mjs','frontend/.env.local.example']}
    for folder in roots:
        base=ROOT/folder
        if base.exists():
            files.update(path for path in base.rglob('*') if path.is_file() and '__pycache__' not in path.parts and path.suffix.lower() in {'.py','.jsx','.js','.mjs','.css','.json','.md','.txt','.csv','.jsonl','.svg','.yml','.yaml'})
    files.update((ROOT/'backend').glob('requirements*.txt'))
    for folder in ['screenshots','diagrams']:
        files.update((OUT/folder).glob('*.png'))
    files.add(OUT/'MoodMentor_Milestone_4_Documentation.pdf')
    files.update((ROOT/'output/documentation').glob('MoodMentor_Milestone_*_Documentation.pdf'))
    source=OUT/'MoodMentor_Source.zip'
    with zipfile.ZipFile(source,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for path in sorted(files):
            if not path.is_file():continue
            relative=path.relative_to(ROOT)
            if path.name.startswith('.env') and path.name not in {'.env.example','.env.local.example'}:raise RuntimeError('Environment file blocked')
            if any(part in {'node_modules','.venv','artifacts','reports','data'} for part in relative.parts):raise RuntimeError('Private/generated directory blocked')
            archive.write(path,relative.as_posix())
    model_zip=OUT/'MoodMentor_DistilBERT_Model.zip'
    model_files=['config.json','milestone2.json','model.safetensors','special_tokens_map.json','tokenizer_config.json','tokenizer.json','vocab.txt']
    with zipfile.ZipFile(model_zip,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for name in model_files:
            archive.write(model/name,'model/'+name)
        archive.writestr('README.txt','MoodMentor local inference artifact. Keep all files together.\n'
                          'Labels: Joy, Sadness, Anger, Fear, Disgust, Optimism.\n'
                          'Scores are uncertain language estimates, not diagnosis. See supplied documentation for evaluation scope.\n'
                          'Checkpoint SHA-256: '+expected+'\n')
    (OUT/'START_HERE.md').write_text('''# MoodMentor Milestone 4 handoff

Prepared by: Hrishikesh D. Nayak.

1. Open MoodMentor_Milestone_4_Documentation.pdf (editable source: docs/MILESTONE_4.md). The documentation folder contains matching Milestone 1, 2 and 3 reports; their editable sources are under docs.
2. Watch MoodMentor_Full_Workflow.webm. All records are synthetic; the demo account is deleted at the end.
3. Extract MoodMentor_Source.zip for the application and examples. Follow docs/DEPLOYMENT.md.
4. The packages folder contains the pip-installable wheel and source distribution. The CLI works without PostgreSQL.
5. Mixed mode additionally needs the wheel's ml extra and MoodMentor_DistilBERT_Model.zip. Extract it and pass the absolute model directory.
6. samples contains actual API PDF/CSV downloads. evidence contains test/build logs, OpenAPI, benchmark reports, checksums and equivalence results.
7. Read docs/LIMITATIONS.md. The batch target is distinct from model macro F1 and HTTP p95. Initial failed benchmark evidence is retained.

SHA256SUMS.txt verifies the delivered components. No real environment files, private databases, raw training datasets or session tokens are included.
''',encoding='utf-8')
    paths=[path for path in OUT.rglob('*') if path.is_file() and path.name not in {'SHA256SUMS.txt','MoodMentor_Milestone4_Submission.zip','submission-manifest.json'}]
    manifest={'source_files':len(files),'checkpoint_sha256':expected,'components':[{'path':path.relative_to(OUT).as_posix(),'bytes':path.stat().st_size,'sha256':digest(path)} for path in sorted(paths)]}
    (OUT/'submission-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    paths.append(OUT/'submission-manifest.json')
    (OUT/'SHA256SUMS.txt').write_text('\n'.join(digest(path)+'  '+path.relative_to(OUT).as_posix() for path in sorted(paths))+'\n',encoding='utf-8')
    paths.append(OUT/'SHA256SUMS.txt')
    with zipfile.ZipFile(OUT/'MoodMentor_Milestone4_Submission.zip','w',zipfile.ZIP_STORED) as archive:
        for path in sorted(paths):archive.write(path,path.relative_to(OUT).as_posix())
    # Validate central directories and compressed payloads; no archive path may escape its root.
    for path in [source,model_zip,OUT/'MoodMentor_Milestone4_Submission.zip']:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:raise RuntimeError('Archive integrity failed: '+path.name)
            if any(name.startswith(('/', '\\')) or '..' in Path(name).parts for name in archive.namelist()):raise RuntimeError('Unsafe archive member')
    print(json.dumps({'submission':str(OUT/'MoodMentor_Milestone4_Submission.zip'),'components':len(paths),'source_files':len(files),'checkpoint_sha256':expected}))


if __name__=='__main__':main()
