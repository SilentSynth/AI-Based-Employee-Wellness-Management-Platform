"""Bounded document extraction shared by the combined analysis flow."""
import io
from pathlib import Path

import pandas as pd
from fastapi import HTTPException, UploadFile

from app.nlp.preprocessor import preprocessor


async def read_document(file: UploadFile):
    filename = file.filename or 'document'
    extension = Path(filename).suffix.lower()
    if extension not in {'.txt', '.csv', '.xlsx', '.pdf'}:
        raise HTTPException(400, 'Choose a TXT, CSV, XLSX or PDF document.')
    content = await file.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, 'Document must be no larger than 5 MB.')
    if not content:
        raise HTTPException(400, 'Uploaded file is empty.')
    try:
        if extension == '.xlsx':
            frame = pd.read_excel(io.BytesIO(content))
            text = '\n'.join(' '.join(str(v).strip() for v in row if pd.notna(v))
                             for row in frame.itertuples(index=False, name=None))
        else:
            reader = {'.txt': preprocessor.extract_from_txt,
                      '.csv': preprocessor.extract_from_csv,
                      '.pdf': preprocessor.extract_from_pdf}[extension]
            text = reader(content)
    except Exception:
        raise HTTPException(400, 'Could not read this document. Try a readable supported file.') from None
    if not preprocessor.clean_text(text):
        raise HTTPException(400, 'No readable text was found in this document.')
    return text, filename, extension[1:] + '_file'
