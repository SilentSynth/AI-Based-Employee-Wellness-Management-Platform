from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.journal import JournalSearch, JournalExport, journal_rows, add_export_recommendations
from moodmentor.exports import export_csv, export_pdf

router = APIRouter(prefix='/journal', tags=['Journal search and export'])


@router.post('/search')
async def search_journal(filters: JournalSearch, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows, total = await journal_rows(db, user.id, filters, filters.limit, filters.offset)
    return {'entries':rows, 'total':total, 'limit':filters.limit, 'offset':filters.offset,
            'timezone':'UTC', 'has_more':filters.offset + len(rows) < total}


@router.post('/export')
async def export_journal(filters: JournalExport, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    records, total = await journal_rows(db, user.id, filters, 500, 0)
    if total > 500:
        raise HTTPException(413, 'Export supports up to 500 matching entries. Narrow the filters and retry.')
    records = await add_export_recommendations(db, user.id, records)
    selected = filters.model_dump(mode='json', exclude={'format'})
    if filters.format == 'csv':
        content = await run_in_threadpool(export_csv, records)
        media_type = 'text/csv; charset=utf-8'
    else:
        content = await run_in_threadpool(export_pdf, records, selected)
        media_type = 'application/pdf'
    return Response(content, media_type=media_type,
                    headers={'Content-Disposition':f'attachment; filename="MoodMentor_Journal.{filters.format}"',
                             'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff'})
