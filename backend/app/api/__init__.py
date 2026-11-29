from urllib.parse import urlsplit

from fastapi import HTTPException, Request

_LOCAL = ("127.0.0.1", "localhost")


def this_computer(request: Request) -> None:
    origin = request.headers.get("origin")
    try:
        if request.url.hostname in _LOCAL and (origin is None or urlsplit(origin).hostname in _LOCAL):
            return
    except ValueError:
        pass  # an unreadable URL is not a local origin
    raise HTTPException(403, "This can only be done from Shortsmith on this computer.")
