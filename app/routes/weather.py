from flask import Blueprint, render_template, current_app

weather_bp = Blueprint("weather", __name__)


@weather_bp.get("/weather")
def weather():
    svc = current_app.extensions.get("weather_service")
    current  = svc.get_current()         if svc else {}
    forecast = svc.get_daily_forecast()  if svc else []
    cfg = {
        "city":            svc.city            if svc else "",
        "latitude":        svc.latitude        if svc else 52.55,
        "longitude":       svc.longitude       if svc else 4.67,
        "refresh_minutes": svc.refresh_minutes if svc else 15,
    }
    return render_template(
        "weather.html",
        current=current, forecast=forecast, cfg=cfg,
    )
