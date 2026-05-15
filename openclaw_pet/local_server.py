"""Local HTTP server that serves chat.html and proxies API requests to OpenClaw."""

from __future__ import annotations

import http.server
import json
import shutil
import socketserver
import subprocess
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

from .logging_setup import get_logger

logger = get_logger("server")

_HERE = Path(__file__).parent
_SESSIONS_DIR = Path.home() / ".openclaw" / "agents" / "main" / "sessions"
_CLI_CACHE: dict[str, tuple[float, bytes]] = {}
_CLI_CACHE_TTL = 30


def _run_openclaw_cli(args: list[str]) -> bytes:
    cache_key = " ".join(args)
    now = time.time()
    if cache_key in _CLI_CACHE:
        ts, data = _CLI_CACHE[cache_key]
        if now - ts < _CLI_CACHE_TTL:
            return data

    openclaw = shutil.which("openclaw")
    if not openclaw:
        return json.dumps({"error": "openclaw not found"}).encode()

    try:
        result = subprocess.run(
            [openclaw] + args,
            capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        data = result.stdout or result.stderr or b"{}"
        _CLI_CACHE[cache_key] = (now, data)
        return data
    except Exception as e:
        return json.dumps({"error": str(e)}).encode()


def _read_session_history(session_id: str, limit: int = 50) -> dict:
    messages: list[dict] = []
    if not session_id:
        return {"messages": messages}
    jsonl_path = _SESSIONS_DIR / f"{session_id}.jsonl"
    if not jsonl_path.exists():
        return {"messages": messages}
    try:
        with jsonl_path.open("r", encoding="utf-8") as f:
            for line in f:
                entry = json.loads(line.strip())
                if entry.get("type") != "message":
                    continue
                msg = entry.get("message", {})
                role = msg.get("role", "")
                if role not in ("user", "assistant"):
                    continue
                content_parts = msg.get("content", "")
                if isinstance(content_parts, list):
                    text = "\n".join(
                        p.get("text", "") for p in content_parts if p.get("type") == "text"
                    )
                else:
                    text = str(content_parts)
                if text:
                    messages.append({"role": role, "content": text})
    except Exception as e:
        logger.debug("Failed to read session history: %s", e)
    if len(messages) > limit:
        messages = messages[-limit:]
    return {"messages": messages}


class _ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


class LocalServer:
    def __init__(self) -> None:
        self._server: _ThreadedHTTPServer | None = None
        self._port: int = 0

    def start(self, api_url: str, token: str) -> int:
        if self._server is not None:
            return self._port

        def handler_factory(*args: object, **kwargs: object) -> _Handler:
            h = _Handler(*args, api_url=api_url, api_token=token, **kwargs)
            return h

        self._server = _ThreadedHTTPServer(("127.0.0.1", 0), handler_factory)
        self._port = self._server.server_address[1]
        t = threading.Thread(target=self._server.serve_forever, daemon=True)
        t.start()
        logger.info("Local server started on port %d", self._port)
        return self._port

    @property
    def port(self) -> int:
        return self._port

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server = None


class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args: object, api_url: str = "", api_token: str = "", **kwargs: object) -> None:
        self._api_url = api_url
        self._api_token = api_token
        super().__init__(*args, directory=str(_HERE), **kwargs)

    def log_message(self, format: str, *args: object) -> None:
        logger.debug(format, *args)

    def do_GET(self) -> None:
        if self.path.startswith("/proxy/"):
            self._proxy("GET")
        elif self.path == "/api/sessions":
            self._cli_endpoint(["sessions", "--json", "--limit", "20"])
        elif self.path == "/api/models":
            self._cli_endpoint(["models", "--status-json"])
        elif self.path.startswith("/api/history"):
            self._serve_history()
        else:
            super().do_GET()

    def do_POST(self) -> None:
        if self.path.startswith("/proxy/"):
            self._proxy("POST")
        else:
            self.send_error(404)

    def do_OPTIONS(self) -> None:
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def _cli_endpoint(self, args: list[str]) -> None:
        data = _run_openclaw_cli(args)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_history(self) -> None:
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        session_id = params.get("sessionId", [""])[0]
        limit = int(params.get("limit", ["50"])[0])

        data = _read_session_history(session_id, limit)
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _proxy(self, method: str) -> None:
        target = self.path[len("/proxy"):]
        url = self._api_url + target

        headers: dict[str, str] = {"Connection": "close"}
        if self._api_token:
            headers["Authorization"] = f"Bearer {self._api_token}"

        body = None
        if method == "POST":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length else None
            ct = self.headers.get("Content-Type")
            if ct:
                headers["Content-Type"] = ct

        sk = self.headers.get("X-OpenClaw-Session-Key")
        if sk:
            headers["X-OpenClaw-Session-Key"] = sk

        model_override = self.headers.get("X-OpenClaw-Model-Override")
        if model_override:
            headers["X-OpenClaw-Model-Override"] = model_override

        try:
            req = urllib.request.Request(url, data=body, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=120) as resp:
                ct = resp.headers.get("Content-Type", "application/json")
                is_stream = "text/event-stream" in ct

                if is_stream:
                    self.send_response(resp.status)
                    self.send_header("Content-Type", ct)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    while True:
                        chunk = resp.read(4096)
                        if not chunk:
                            break
                        self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                        self.wfile.flush()
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
                else:
                    resp_body = resp.read()
                    self.send_response(resp.status)
                    self.send_header("Content-Type", ct)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Length", str(len(resp_body)))
                    self.end_headers()
                    self.wfile.write(resp_body)
        except urllib.error.HTTPError as e:
            body_bytes = e.read() if hasattr(e, "read") else b""
            logger.warning("Upstream HTTP %d for %s %s", e.code, method, url)
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body_bytes)))
            self.end_headers()
            self.wfile.write(body_bytes)
        except Exception as e:
            logger.debug("Proxy error: %s %s: %s", method, url, e)
            err = json.dumps({"error": str(e)}).encode()
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)


_default_server = LocalServer()


def start_local_server(api_url: str, token: str) -> int:
    return _default_server.start(api_url, token)


def get_local_port() -> int:
    return _default_server.port
