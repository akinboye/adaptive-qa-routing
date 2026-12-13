"""Flask application factory."""
from flask import Flask, jsonify, render_template, request

from app.config import config
from app.router.query_router import answer_question


def create_app():
    app = Flask(__name__)
    app.config.from_object(config)

    @app.route("/", methods=["GET"])
    def index():
        return render_template("index.html")

    @app.route("/ask", methods=["POST"])
    def ask_form():
        """Handles the web-form submission and re-renders the page with the result."""
        question = request.form.get("question", "").strip()
        result = answer_question(question) if question else None
        return render_template("index.html", question=question, result=result)

    @app.route("/api/ask", methods=["GET", "POST"])
    def ask_api():
        """JSON API: GET /api/ask?q=... or POST {"question": "..."}"""
        if request.method == "POST":
            payload = request.get_json(silent=True) or {}
            question = payload.get("question", "").strip()
        else:
            question = request.args.get("q", "").strip()

        if not question:
            return jsonify({"error": "Provide a question via 'q' (GET) or 'question' (POST JSON)."}), 400

        result = answer_question(question)
        return jsonify(result)

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok"})

    return app
