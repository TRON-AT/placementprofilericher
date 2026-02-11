from __future__ import annotations

from typing import Optional

from flask import Flask, Response, jsonify, request
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import BadRequest, HTTPException

from config import Config
from enrich.controller import run_enrichment


def create_app() -> Flask:
    """Application factory for the Placement Profile Enricher API."""
    app = Flask(__name__)
    app.config.from_object(Config)

    @app.errorhandler(BadRequest)
    def handle_bad_request(error: BadRequest) -> Response:
        """Return JSON response for validation-related 400 errors."""
        response = jsonify({"error": error.description or "Invalid request"})
        response.status_code = 400
        return response

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception) -> Response:
        """
        Return a generic JSON response for unexpected server errors.

        HTTPException instances are passed through to allow specific handlers
        (such as BadRequest) to operate normally.
        """
        import traceback
        
        if isinstance(error, HTTPException):
            raise error

        # Log the full traceback for debugging
        print(f"ERROR: {type(error).__name__}: {error}")
        traceback.print_exc()

        response = jsonify({"error": "Internal server error"})
        response.status_code = 500
        return response

    @app.route("/enrich", methods=["POST"])
    def enrich() -> Response:
        """Handle Excel upload and delegate enrichment to the controller."""
        excel_file = _get_excel_file_from_request()
        return run_enrichment(excel_file)

    @app.route("/")
    def index() -> Response:
        """Return a simple upload form for testing the API."""
        html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Placement Profile Enricher</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; }
                .container { max-width: 600px; margin: 0 auto; }
                .upload-form {
                    border: 2px dashed #ccc;
                    padding: 20px;
                    text-align: center;
                    border-radius: 10px;
                }
                input[type="file"] { margin: 10px 0; }
                button {
                    background-color: #4CAF50;
                    color: white;
                    padding: 10px 20px;
                    border: none;
                    border-radius: 5px;
                    cursor: pointer;
                }
                button:hover { background-color: #45a049; }
                .info { background-color: #f0f0f0; padding: 15px; border-radius: 5px; margin: 20px 0; }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>Placement Profile Enricher</h1>
                <div class="info">
                    <h3>Excel File Requirements:</h3>
                    <p>Your Excel file should contain these columns:</p>
                    <ul>
                        <li><strong>RollNo</strong> - Student roll number</li>
                        <li><strong>LeetCodeURL</strong> - LeetCode profile URL</li>
                        <li><strong>CodeforcesURL</strong> - Codeforces profile URL</li>
                        <li><strong>LinkedInURL</strong> - LinkedIn profile URL</li>
                        <li><strong>GitHubURL</strong> - GitHub profile URL</li>
                    </ul>
                </div>
                
                <div class="upload-form">
                    <h2>Upload Excel File</h2>
                    <form action="/enrich" method="post" enctype="multipart/form-data">
                        <input type="file" name="excel" accept=".xlsx" required>
                        <br>
                        <button type="submit">Upload and Enrich</button>
                    </form>
                </div>
            </div>
        </body>
        </html>
        """
        return html

    return app


def _get_excel_file_from_request() -> FileStorage:
    """Extract and validate the uploaded Excel file from the current request."""
    if "excel" not in request.files:
        raise BadRequest("Missing 'excel' file in form data")

    file: FileStorage = request.files["excel"]

    if file.filename is None or file.filename.strip() == "":
        raise BadRequest("Uploaded file must have a filename")

    if not file.filename.lower().endswith(".xlsx"):
        raise BadRequest("File must have a .xlsx extension")

    if not _is_valid_excel_mimetype(file.mimetype):
        raise BadRequest("File MIME type must be an Excel .xlsx document")

    return file


def _is_valid_excel_mimetype(mimetype: Optional[str]) -> bool:
    """Return True if the provided MIME type represents an Excel .xlsx file."""
    if mimetype is None:
        return False

    allowed_mimetypes = {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
    }
    return mimetype in allowed_mimetypes