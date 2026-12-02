"""Capture reproducible final checks, including their actual exit codes."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter

root=Path(__file__).resolve().parents[1]
out=root/'output/milestone4/evidence';out.mkdir(parents=True,exist_ok=True)
checks=[('backend-regression',[sys.executable,'-m','unittest','discover','-s','tests','-v'],root/'backend'),
        ('frontend-build',['node','node_modules/next/dist/bin/next','build'],root/'frontend')]
parser=argparse.ArgumentParser();parser.add_argument('--frontend-only',action='store_true');args=parser.parse_args()
summary=[]
if args.frontend_only:
    checks=[row for row in checks if row[0]=='frontend-build']
    path=out/'verification-summary.json'
    summary=[row for row in json.loads(path.read_text()) if row['check']!='frontend-build'] if path.exists() else []
for name,command,cwd in checks:
    start=perf_counter()
    result=subprocess.run(command,cwd=cwd,capture_output=True,text=True,encoding='utf-8',errors='replace')
    log=result.stdout+result.stderr
    (out/(name+'.log')).write_text(log,encoding='utf-8')
    match=re.search(r'Ran (\d+) tests',log)
    row={'check':name,'exit_code':result.returncode,'passed':result.returncode==0,'seconds':round(perf_counter()-start,3),
         'tests':int(match.group(1)) if match else None,'log':name+'.log'}
    summary.append(row);print(json.dumps(row),flush=True)
(out/'verification-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
raise SystemExit(0 if all(row['passed'] for row in summary) else 1)
