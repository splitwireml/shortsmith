"""Run the Shortsmith server child on this computer only."""

import os
import sys
import threading
import webbrowser

import uvicorn

from app.config import Config
from app.main import create_app


def main() -> None:
    port = int(os.environ.get("SHORTSMITH_PORT", "8484"))
    app = create_app(Config())
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port))
    app.state.server = server
    if "--open-browser" in sys.argv:
        threading.Timer(1.0, webbrowser.open, args=(f"http://127.0.0.1:{port}",)).start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass  # Uvicorn re-raises Ctrl+C after its graceful shutdown.
    except SystemExit:
        sys.exit(1)  # Uvicorn's startup failure code 3 is our restart signal.
    sys.exit(app.state.exit_code or 0)


if __name__ == "__main__":
    main()
