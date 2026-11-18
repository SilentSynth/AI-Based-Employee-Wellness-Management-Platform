"""
MoodMentor Insights Export API Endpoint
GET /api/v1/insights/export
Generates an executive-ready .xlsx workbook containing:
  1) "Summary & Trends" — Aggregated mood metrics & emotion breakdown across time.
  2) "Raw Logs" — Full reflection records with timestamps, text snippets, sentiment polarity, and detected VADER scores.
"""

import io
from datetime import datetime, timezone
from typing import List

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.user import User
from app.models.checkin import CheckInLog
from app.api.deps import get_current_user

router = APIRouter(prefix="/insights", tags=["Insights Export"])


@router.get("/export")
async def export_insights_xlsx(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Exports the current user's emotional reflection history as a formatted Excel workbook.
    Returns two sheets: 'Summary & Trends' and 'Raw Logs'.
    """

    # 1. Fetch check-in logs for current user
    stmt = (
        select(CheckInLog)
        .where(CheckInLog.user_id == current_user.id)
        .order_by(desc(CheckInLog.created_at))
    )
    result = await db.execute(stmt)
    logs: List[CheckInLog] = result.scalars().all()

    # 2. Extract raw rows & calculate aggregates
    raw_rows = []
    total = len(logs)
    pos_count = 0
    neu_count = 0
    neg_count = 0
    compound_sum = 0.0
    pos_sum = 0.0
    neu_sum = 0.0
    neg_sum = 0.0

    for log in logs:
        scores = log.vader_scores or {}
        comp = float(scores.get("compound", 0.0))
        pos = float(scores.get("pos", 0.0))
        neu = float(scores.get("neu", 0.0))
        neg = float(scores.get("neg", 0.0))

        compound_sum += comp
        pos_sum += pos
        neu_sum += neu
        neg_sum += neg

        tag = log.sentiment_tag or ("Positive" if comp >= 0.05 else "Negative" if comp <= -0.05 else "Neutral")
        if tag == "Positive":
            pos_count += 1
        elif tag == "Negative":
            neg_count += 1
        else:
            neu_count += 1

        created_str = (
            log.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
            if log.created_at
            else "N/A"
        )

        raw_rows.append({
            "Timestamp": created_str,
            "Text Snippet": log.raw_text or "",
            "Sentiment Polarity": tag,
            "Compound Score": round(comp, 4),
            "Positive Score": round(pos, 4),
            "Neutral Score": round(neu, 4),
            "Negative Score": round(neg, 4),
            "Source Type": log.source_type or "direct_text",
            "Source Filename": log.source_filename or "—",
        })

    # Summary Metrics
    avg_compound = round(compound_sum / total, 4) if total > 0 else 0.0
    avg_pos = round(pos_sum / total, 4) if total > 0 else 0.0
    avg_neu = round(neu_sum / total, 4) if total > 0 else 0.0
    avg_neg = round(neg_sum / total, 4) if total > 0 else 0.0

    if avg_compound >= 0.05:
        overall_sentiment = "Positive"
    elif avg_compound <= -0.05:
        overall_sentiment = "Negative"
    else:
        overall_sentiment = "Neutral"

    pos_pct = f"{round((pos_count / total) * 100, 1)}%" if total > 0 else "0.0%"
    neu_pct = f"{round((neu_count / total) * 100, 1)}%" if total > 0 else "0.0%"
    neg_pct = f"{round((neg_count / total) * 100, 1)}%" if total > 0 else "0.0%"

    df_metrics = pd.DataFrame([
        {"Metric": "User Account", "Value": current_user.email},
        {"Metric": "Export Generated", "Value": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")},
        {"Metric": "Total Reflections Analyzed", "Value": total},
        {"Metric": "Overall Emotional State", "Value": overall_sentiment},
        {"Metric": "Average Compound Score (-1.0 to +1.0)", "Value": avg_compound},
        {"Metric": "Positive Reflections Count", "Value": pos_count},
        {"Metric": "Positive Reflections Ratio", "Value": pos_pct},
        {"Metric": "Neutral Reflections Count", "Value": neu_count},
        {"Metric": "Neutral Reflections Ratio", "Value": neu_pct},
        {"Metric": "Negative Reflections Count", "Value": neg_count},
        {"Metric": "Negative Reflections Ratio", "Value": neg_pct},
        {"Metric": "Average Positive Emotion Score", "Value": avg_pos},
        {"Metric": "Average Neutral Emotion Score", "Value": avg_neu},
        {"Metric": "Average Negative Emotion Score", "Value": avg_neg},
    ])

    # Raw Logs DataFrame
    df_raw = pd.DataFrame(raw_rows) if raw_rows else pd.DataFrame(
        columns=[
            "Timestamp", "Text Snippet", "Sentiment Polarity",
            "Compound Score", "Positive Score", "Neutral Score",
            "Negative Score", "Source Type", "Source Filename"
        ]
    )

    # Monthly Trends & Emotion Breakdown DataFrame
    if not df_raw.empty and "Timestamp" in df_raw.columns:
        df_raw["_date_parsed"] = pd.to_datetime(df_raw["Timestamp"], errors="coerce")
        df_raw["Month"] = df_raw["_date_parsed"].dt.to_period("M").astype(str)
        df_trends = (
            df_raw.groupby("Month")
            .agg(
                Total_Reflections=("Compound Score", "count"),
                Avg_Compound=("Compound Score", "mean"),
                Positive_Count=("Sentiment Polarity", lambda s: (s == "Positive").sum()),
                Neutral_Count=("Sentiment Polarity", lambda s: (s == "Neutral").sum()),
                Negative_Count=("Sentiment Polarity", lambda s: (s == "Negative").sum()),
                Avg_Pos_Score=("Positive Score", "mean"),
                Avg_Neu_Score=("Neutral Score", "mean"),
                Avg_Neg_Score=("Negative Score", "mean"),
            )
            .reset_index()
        )
        df_trends.rename(
            columns={
                "Month": "Month / Period",
                "Total_Reflections": "Total Reflections",
                "Avg_Compound": "Avg Compound Score",
                "Positive_Count": "Positive Count",
                "Neutral_Count": "Neutral Count",
                "Negative_Count": "Negative Count",
                "Avg_Pos_Score": "Avg Positive Score",
                "Avg_Neu_Score": "Avg Neutral Score",
                "Avg_Neg_Score": "Avg Negative Score",
            },
            inplace=True,
        )
        df_trends["Avg Compound Score"] = df_trends["Avg Compound Score"].round(4)
        df_trends["Avg Positive Score"] = df_trends["Avg Positive Score"].round(4)
        df_trends["Avg Neutral Score"] = df_trends["Avg Neutral Score"].round(4)
        df_trends["Avg Negative Score"] = df_trends["Avg Negative Score"].round(4)
        df_raw.drop(columns=["_date_parsed", "Month"], inplace=True, errors="ignore")
    else:
        df_trends = pd.DataFrame(
            columns=[
                "Month / Period", "Total Reflections", "Avg Compound Score",
                "Positive Count", "Neutral Count", "Negative Count",
                "Avg Positive Score", "Avg Neutral Score", "Avg Negative Score"
            ]
        )

    # 3. Build .xlsx Workbook in-memory using openpyxl
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        # ── Sheet 1: Summary & Trends ─────────────────────────────────
        # Write top section: Aggregated Mood Metrics
        df_metrics.to_excel(
            writer,
            sheet_name="Summary & Trends",
            index=False,
            startrow=1,
            startcol=0,
        )

        # Write bottom section: Emotion Breakdown & Monthly Trends
        start_trends_row = len(df_metrics) + 4
        df_trends.to_excel(
            writer,
            sheet_name="Summary & Trends",
            index=False,
            startrow=start_trends_row,
            startcol=0,
        )

        # ── Sheet 2: Raw Logs ─────────────────────────────────────────
        df_raw.to_excel(
            writer,
            sheet_name="Raw Logs",
            index=False,
            startrow=0,
            startcol=0,
        )

        # ── Format Workbook Styles with OpenPyXL ───────────────────────
        header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        section_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        section_font = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
        bold_font = Font(name="Calibri", size=11, bold=True)
        thin_border = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )

        # Format "Summary & Trends"
        ws_sum = writer.sheets["Summary & Trends"]
        ws_sum.views.sheetView[0].showGridLines = True

        # Banner for Section 1
        ws_sum.cell(row=1, column=1, value="AGGREGATED MOOD METRICS & OVERVIEW")
        ws_sum.cell(row=1, column=1).font = section_font
        ws_sum.cell(row=1, column=1).fill = section_fill
        ws_sum.cell(row=1, column=2).fill = section_fill

        # Table header for metrics
        for col_idx in (1, 2):
            cell = ws_sum.cell(row=2, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill

        # Banner for Section 2
        ws_sum.cell(row=start_trends_row, column=1, value="MONTHLY EMOTION BREAKDOWN & MOOD TRENDS")
        ws_sum.cell(row=start_trends_row, column=1).font = section_font
        ws_sum.cell(row=start_trends_row, column=1).fill = section_fill
        for c in range(2, max(len(df_trends.columns) + 1, 3)):
            ws_sum.cell(row=start_trends_row, column=c).fill = section_fill

        # Table header for trends
        for col_idx in range(1, len(df_trends.columns) + 1):
            cell = ws_sum.cell(row=start_trends_row + 1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill

        # Adjust column widths on Summary & Trends
        for col in ws_sum.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws_sum.column_dimensions[col_letter].width = max(min(max_len + 4, 45), 18)

        # Format "Raw Logs"
        ws_raw = writer.sheets["Raw Logs"]
        ws_raw.views.sheetView[0].showGridLines = True

        for col_idx in range(1, len(df_raw.columns) + 1):
            cell = ws_raw.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for row in ws_raw.iter_rows(min_row=2, max_row=len(df_raw) + 1, min_col=1, max_col=len(df_raw.columns)):
            for cell in row:
                cell.border = thin_border
                if cell.column == 2:  # Text Snippet
                    cell.alignment = Alignment(wrap_text=True, vertical="top")

        # Auto-size columns on Raw Logs
        for col in ws_raw.columns:
            col_letter = get_column_letter(col[0].column)
            if col_letter == "B":
                ws_raw.column_dimensions[col_letter].width = 50
            else:
                max_len = max(len(str(cell.value or "")) for cell in col)
                ws_raw.column_dimensions[col_letter].width = max(min(max_len + 4, 30), 14)

    buffer.seek(0)

    # 4. Return StreamingResponse with exact required headers
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=MoodMentor_Insights.xlsx"},
    )
