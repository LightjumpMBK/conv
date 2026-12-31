import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .core import init_db, search


class AppServer(ThreadingHTTPServer):
    def __init__(self, address, db_path):
        self.db_path = str(db_path)
        super().__init__(address, RequestHandler)


class RequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_html(200, self.index_content())
        elif parsed.path == "/api/health":
            self.send_json(200, {"status": "ok"})
        elif parsed.path == "/api/search":
            self.handle_search(parsed.query)
        else:
            self.send_json(404, {"error": "Route introuvable."})

    def handle_search(self, query):
        params = parse_qs(query)
        try:
            result = search(
                self.server.db_path,
                params.get("nom", [""])[0],
                params.get("prenom", [""])[0],
                params.get("ville", [""])[0],
            )
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except sqlite3.Error:
            self.send_json(500, {"error": "La base de données est indisponible."})
        else:
            self.send_json(200, result)

    def index_content(self):
        template = Path(__file__).parent / "templates" / "index.html"
        return template.read_bytes()

    def send_html(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def run_server(db_path, port=8000):
    init_db(db_path)
    server = AppServer(("127.0.0.1", port), db_path)
    print(f"Application locale : http://127.0.0.1:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
