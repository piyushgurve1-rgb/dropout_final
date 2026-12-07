"""Application entry point."""
from __future__ import annotations

import os

from backend import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_ENV", "development") == "development"
    app.run(host="127.0.0.1", port=port, debug=debug)
#ggyghgh