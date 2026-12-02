"""Read-only aggregate report for an explicitly supplied consenting pilot cohort."""
import argparse
import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine
from app.models.recommendation import Recommendation


async def export(args):
    source=Path(args.cohort)
    cohort=json.loads(source.read_text())
    users=cohort.get('user_ids',[])
    if (not isinstance(users,list) or not users or any(not isinstance(u,str) or not u for u in users)
            or len(users)!=len(set(users))): raise SystemExit('Provide a nonempty, unique list of real consenting pilot user IDs.')
    evidence=cohort.get('consent_evidence_reference','').strip()
    if not evidence or 'fill' in evidence.casefold(): raise SystemExit('Record the actual pilot consent evidence reference first.')
    minimum=cohort.get('minimum_decisions')
    if not isinstance(minimum,int) or isinstance(minimum,bool) or minimum<1:
        raise SystemExit('Set minimum_decisions to the sample requirement agreed with your mentor before the pilot.')
    async with AsyncSessionLocal() as db:
        rows=(await db.execute(select(Recommendation.user_id,Recommendation.decision)
              .where(Recommendation.user_id.in_(users)))).all()
    await engine.dispose()
    counts={k:sum(row.decision==k for row in rows) for k in ['accepted','rejected','pending']}
    decided=counts['accepted']+counts['rejected']
    rate=counts['accepted']/decided if decided else None
    result={'cohort_label':cohort.get('label','Unnamed pilot'),'timestamp_utc':datetime.now(timezone.utc).isoformat(),
            'cohort_file_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'consent_reference_supplied':True,'consent_verified_by_software':False,
            'enrolled_participants':len(users),'participants_issued_suggestions':len({r.user_id for r in rows}),
            'participants_responded':len({r.user_id for r in rows if r.decision!='pending'}),
            'issued':len(rows),**counts,'decided':decided,'acceptance_rate':rate,'target':.75,
            'minimum_decisions':minimum,'minimum_sample_met':decided>=minimum,
            'target_met':rate>=.75 and decided>=minimum if rate is not None else None,
            'definition':'One current decision per recommendation; accepted/(accepted+rejected). Pending excluded and reported.',
            'limitations':'Observational user feedback, not emotion accuracy or clinical benefit. Cohort/consent and representativeness require human review. No text, account IDs or tokens are exported.'}
    Path(args.output).parent.mkdir(parents=True,exist_ok=True)
    Path(args.output).write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--cohort',required=True)
    p.add_argument('--output',default='reports/milestone3/pilot.json')
    asyncio.run(export(p.parse_args()))
