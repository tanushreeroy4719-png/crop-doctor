"""
AgriSmart AI - farmer-facing web interface.

Run:
    python src/app.py
Then open http://localhost:5000, drop in a leaf photo, and see the
diagnosis, confidence score, and treatment advice.
"""
import os
import sys
import tempfile
from pathlib import Path

from flask import Flask, request, render_template, jsonify
from PIL import UnidentifiedImageError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from model.predict import predict_proba  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"}

# Reject oversized uploads before they are read into memory / written to disk.
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB


@app.errorhandler(413)
def too_large(_e):
    return jsonify({"error": "That image is too large. Please upload one under 10 MB."}), 413


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/predict", methods=["POST"])
def predict_endpoint():
    file = request.files.get("file")
    if not file or file.filename == "":
        return jsonify({"error": "Please choose an image."}), 400

    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXT:
        return jsonify({"error": "Please upload a JPG, PNG, or WEBP image."}), 400

    tmp_fd, tmp_path = tempfile.mkstemp(suffix=suffix)
    os.close(tmp_fd)
    try:
        file.save(tmp_path)
        try:
            result = predict_proba(tmp_path)
            return jsonify(result)
        except FileNotFoundError as e:
            # Must come before OSError (its parent class): missing model weights.
            return jsonify({"error": str(e)}), 500
        except (UnidentifiedImageError, OSError, ValueError):
            # The upload itself is unreadable / corrupt: the client's problem.
            return jsonify({"error": "Could not read that image. Please upload a valid leaf photo."}), 400
        except Exception:
            # Anything else (e.g. model/checkpoint errors) is a server problem,
            # not a bad image, so don't blame the user for it.
            app.logger.exception("Prediction failed")
            return jsonify({"error": "Something went wrong while analysing the image. Please try again."}), 500
    finally:
        os.remove(tmp_path)


if __name__ == "__main__":
    # Debug mode exposes the Werkzeug interactive debugger (remote code
    # execution) to anyone who can reach the port, so it is opt-in only.
    # Enable locally with: FLASK_DEBUG=1 python src/app.py
    app.run(host="0.0.0.0", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
