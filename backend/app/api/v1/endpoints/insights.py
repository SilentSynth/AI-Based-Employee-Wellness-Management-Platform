"""
Alias to app.api.routes_insights for compatibility.
"""

from app.api.routes_insights import router, export_insights_xlsx

__all__ = ["router", "export_insights_xlsx"]
