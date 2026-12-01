"""Tiny local web server that catches an OAuth redirect and hands back the code."""

from __future__ import annotations

import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

SUCCESS_PAGE = (
    "<html><body style='font-family:sans-serif;background:#111;color:#eee;text-align:center;"
    "padding-top:20vh'><h2>Done. You can close this tab and go back to the maze.</h2>"
    "</body></html>"
)


class OAuthError(RuntimeError):
    pass


def _parse(url_or_query: str) -> dict[str, str]:
    query = urlparse(url_or_query).query if "?" in url_or_query else url_or_query
    return {k: v[0] for k, v in parse_qs(query).items()}


def wait_for_code(
    auth_url: str, *, host: str, port: int, path: str, state: str,
    timeout: float = 180, ask_for_url=input,
) -> str:
    """Open the browser at auth_url and wait for the provider to redirect back.

    If nothing arrives in time, the player can paste the redirect URL by hand.
    """
    result: dict[str, str] = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path.rstrip("/") != path.rstrip("/"):
                self.send_response(404)
                self.end_headers()
                return
            result.update(_parse(parsed.query))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(SUCCESS_PAGE.encode("utf-8"))
            done.set()

        def log_message(self, *_):
            pass

    try:
        server = HTTPServer((host, port), Handler)
    except OSError as exc:
        raise OAuthError(f"Port {port} is busy. Close whatever uses it, or set OAUTH_PORT.") from exc

    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        if not webbrowser.open(auth_url, new=2):
            print(f"Open this link to log in:\n{auth_url}")
        done.wait(timeout)
    finally:
        server.shutdown()
        server.server_close()

    if not result:
        pasted = ask_for_url("Login didn't come back automatically. Paste the full URL you "
                             "were redirected to: ").strip()
        result = _parse(pasted)

    if "error" in result:
        raise OAuthError(f"Login was cancelled or refused: {result['error']}")
    if result.get("state") != state:
        raise OAuthError("Login response didn't match this request (state mismatch).")
    if not result.get("code"):
        raise OAuthError("No authorization code received.")
    return result["code"]
