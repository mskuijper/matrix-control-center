from flask import Blueprint, render_template
scrolltext_bp = Blueprint("scrolltext", __name__)

@scrolltext_bp.get("/scrolltext")
def scrolltext():
    return render_template("scrolltext.html")
