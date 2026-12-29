"""Dispatch embedded UI requests directly to LocaPort's WSGI application."""

from werkzeug.wrappers import Request, Response

ORIGIN = "locaport://app"
SESSION_HEADER = "X-LocaPort-Session"
STATUS_HEADER = "X-LocaPort-Status"
CSV_PATH = "/api/fuel/import"
CSV_LIMIT = 4 * 1024 * 1024
JSON_LIMIT = 16 * 1024
RESPONSE_HEADERS = frozenset(
    {
        "Content-Security-Policy",
        "X-Content-Type-Options",
        "Referrer-Policy",
        "Permissions-Policy",
        "Cache-Control",
        "Cross-Origin-Resource-Policy",
        SESSION_HEADER,
    }
)


def public_page(path):
    return path in ("/", "/faq", "/credits", "/license") or path.startswith(
        "/static/"
    )


def permitted(path, method, initiator):
    # Native navigation has no initiator. Only our own page can make calls
    # that start discovery, control a phone or send data to an online feed.
    if method not in ("GET", "POST") or not path.startswith("/"):
        return False
    if "//" in path or "\\" in path or ".." in path or "%" in path:
        return False
    if method == "GET" and public_page(path):
        return initiator in ("", ORIGIN)
    return initiator == ORIGIN


def dispatch(app, path, method, headers, body, *, query_string=""):
    # Reuse the same validators, error handlers, session checks and CSP.
    # The synthetic WSGI environment never connects to a host.
    request = Request.from_values(
        path=path,
        method=method,
        headers=headers,
        data=body,
        query_string=query_string,
    )
    # A missing token from the desktop means "disconnected". Check that
    # expectation under the same lock as the operation, including on exit.
    request.environ["locaport.check_session"] = path in {
        "/set_location",
        "/stop_location",
        "/stop_tunnel",
        "/exit",
    }
    with Response.from_app(app, request.environ, buffered=True) as response:
        # Windows can associate JS files with text/plain. Keep nosniff on
        # and serve these bundled files consistently across platforms.
        mime = response.mimetype
        if path.startswith("/static/"):
            if path.endswith(".js"):
                mime = "text/javascript"
            elif path.endswith(".css"):
                mime = "text/css"
            elif path.endswith(".svg"):
                mime = "image/svg+xml"
            elif mime in ("application/octet-stream", "text/markdown"):
                mime = "text/plain"
        forwarded = {
            key: value
            for key, value in response.headers.items()
            if key in RESPONSE_HEADERS
        }
        # Qt's scheme handler can't set an HTTP status line.
        forwarded[STATUS_HEADER] = str(response.status_code)
        return mime, forwarded, response.get_data()
