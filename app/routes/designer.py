from flask import Blueprint, render_template, current_app
designer_bp = Blueprint("designer", __name__)

@designer_bp.get("/designer")
def designer():
    return render_template("designer.html")
