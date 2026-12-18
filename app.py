"""Start the service:  python app.py   (listens on http://localhost:8000, set PORT to change)."""
import os

from alcovia.server import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
