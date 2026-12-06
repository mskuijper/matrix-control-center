from flask import Blueprint, render_template, current_app
from app.services.system_service import get_system_stats

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/")
@dashboard_bp.get("/dashboard")
def dashboard():
    return render_template("dashboard.html")
