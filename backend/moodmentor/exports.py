"""CSV/PDF exports of explicitly supplied records; no database or network access."""
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape


def result_records(results):
    return [{'id':str(i+1), 'raw_text':row['text'], 'created_at':None,
             'sentiment_tag':row['baseline']['polarity'], 'vader_scores':row['baseline']['scores'],
             'emotions':(row.get('transformer') or {}).get('emotions', []),
             'recommendations':row.get('recommendations', []), 'source_filename':None}
            for i, row in enumerate(results)]


def safe_cell(value):
    if not isinstance(value, str):
        return value
    # Prevent spreadsheet formula execution while retaining the original string after a quote.
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')) else value


def export_csv(records):
    handle = io.StringIO(newline='')
    writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
    writer.writerow(['entry_id', 'created_at', 'text', 'sentiment', 'compound', 'positive', 'neutral', 'negative',
                     'emotions', 'emotion_scores', 'source_filename', 'suggestions_and_feedback'])
    for row in records:
        scores = row.get('vader_scores') or {}
        emotions = row.get('emotions') or []
        suggestions = [{key:card.get(key) for key in ['title','body','decision','feedback_comment']} for card in row.get('recommendations', [])]
        values = [row.get('id',''), str(row.get('created_at') or ''), row.get('raw_text',''), row.get('sentiment_tag',''),
                  scores.get('compound',''), scores.get('pos',''), scores.get('neu',''), scores.get('neg',''),
                  '|'.join(item['label'] for item in emotions), json.dumps(emotions, ensure_ascii=False),
                  row.get('source_filename') or '', json.dumps(suggestions, ensure_ascii=False)]
        writer.writerow([safe_cell(value) for value in values])
    return handle.getvalue().encode('utf-8-sig')


def export_pdf(records, filters=None):
    from reportlab import __file__ as reportlab_file
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable, KeepTogether
    if 'MoodMentorExport' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('MoodMentorExport', str(Path(reportlab_file).parent / 'fonts/Vera.ttf')))
    styles = getSampleStyleSheet()
    body = ParagraphStyle('MMBody', fontName='MoodMentorExport', fontSize=9, leading=14, spaceAfter=8, alignment=TA_LEFT, splitLongWords=True)
    small = ParagraphStyle('MMSmall', parent=body, fontSize=8, leading=12, textColor=colors.HexColor('#596079'))
    heading = ParagraphStyle('MMHeading', parent=body, fontSize=12, leading=18, spaceBefore=15, textColor=colors.HexColor('#59467e'))
    title = ParagraphStyle('MMTitle', parent=heading, fontSize=23, leading=29, spaceBefore=0)
    def p(text, style=body):
        return Paragraph(escape(str(text)).replace('\n', '<br/>'), style)
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=46, bottomMargin=46,
                            title='MoodMentor Journal Export', author='MoodMentor')
    story = [p('MoodMentor', title), p('Journal and saved analysis export', heading),
             p(f"Generated {datetime.now(timezone.utc).strftime('%d %B %Y, %H:%M UTC')} | {len(records)} entries", small),
             p('Private export. Results describe language and are not a diagnosis.', small)]
    if filters:
        selected = ', '.join(f'{key}: {value}' for key,value in filters.items() if value)
        story.append(p('Filters: ' + (selected or 'All entries'), small))
    if not records:
        story.append(p('No entries match these filters.'))
    for index, row in enumerate(records, 1):
        story.extend([KeepTogether([p(f'Entry {index}', heading), p(str(row.get('created_at') or 'Local analysis'), small)]),
                      p(row.get('raw_text',''))])
        scores = row.get('vader_scores') or {}
        compound = scores.get('compound')
        story.append(p(f"VADER: {row.get('sentiment_tag','Unknown')} | Compound: {compound if compound is not None else 'Unavailable'}", small))
        parts = ' | '.join(f"{label}: {scores[key]*100:.1f}%" for label,key in [('Positive','pos'),('Neutral','neu'),('Negative','neg')] if isinstance(scores.get(key), (int,float)))
        story.append(p(parts, small))
        labels = ', '.join(item['label'] + (f" ({item['confidence']*100:.1f}%)" if isinstance(item.get('confidence'),(int,float)) else '') for item in row.get('emotions', []))
        story.append(p('Saved emotions: ' + (labels or 'No selected emotion result available'), small))
        if row.get('source_filename'):
            story.append(p('Source: ' + row['source_filename'], small))
        for card in row.get('recommendations', []):
            story.append(p(f"Suggestion: {card['title']} | {card.get('decision','pending')}", small))
            story.append(p(card.get('body',''), small))
            if card.get('feedback_comment'):
                story.append(p('Your feedback: ' + card['feedback_comment'], small))
        story.extend([Spacer(1,8), HRFlowable(width='100%', thickness=.5, color=colors.HexColor('#dedbe8'))])
    def footer(canvas, doc):
        canvas.saveState(); canvas.setFont('MoodMentorExport', 8); canvas.setFillColor(colors.HexColor('#596079'))
        canvas.drawString(42,25,'MoodMentor | Language analysis, not a diagnosis')
        canvas.drawRightString(A4[0]-42,25,str(doc.page)); canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
