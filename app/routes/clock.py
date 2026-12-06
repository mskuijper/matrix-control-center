from flask import Blueprint, render_template
clock_bp = Blueprint("clock", __name__)

@clock_bp.get("/clock")
def clock():
    return render_template("clock.html")
