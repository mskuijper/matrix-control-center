from flask import Blueprint, render_template
fanshim_bp = Blueprint("fanshim", __name__)

@fanshim_bp.get("/fanshim")
def fanshim():
    return render_template("fanshim.html")
