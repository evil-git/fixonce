"""Run with: python app.py --open"""
import argparse
import hmac
import json
import re
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import store

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def reply(self, status, body, mime="application/json"):
        if mime == "application/json":
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)

    def check_warden(self):
        supplied = self.headers.get("X-Warden-Key", "").encode()
        if not hmac.compare_digest(supplied, self.server.warden_key.encode()):
            raise store.Problem("Enter the warden key printed in the server window.", 403)

    def handle_request(self):
        path = urlsplit(self.path).path
        try:
            port = self.server.server_port
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if not self.server.hosted and self.headers.get("Host") not in hosts:
                raise store.Problem("Open FixOnce using the local address in the server window.", 403)
            if self.command == "GET" and path in ASSETS:
                name, mime = ASSETS[path]
                return self.reply(200, (ROOT / "web" / name).read_bytes(), mime)
            data = {}
            if self.command == "POST":
                origin = self.headers.get("Origin")
                scheme = "https://" if self.server.hosted else "http://"
                if origin and origin != scheme + self.headers["Host"]:
                    raise store.Problem("This request came from a different site.", 403)
                if self.headers.get_content_type() != "application/json":
                    raise store.Problem("Send a JSON object.", 415)
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    raise store.Problem("Invalid request length.")
                if not 0 < length <= 16384:
                    raise store.Problem("Request is empty or too large.", 413)
                try:
                    data = json.loads(self.rfile.read(length))
                except (ValueError, UnicodeError):
                    raise store.Problem("Invalid JSON.")
                if not isinstance(data, dict):
                    raise store.Problem("Send a JSON object.")
            if path.startswith("/api/warden/"):
                self.check_warden()
            writing = self.command == "POST" and path != "/api/track"
            result = self.run_query(path, data, writing)
            self.reply(200, result)
        except store.Problem as exc:
            self.reply(exc.status, {"error": str(exc)})

    def run_query(self, path, data, writing):
        with store.connection(self.server.db_path, writing) as db:
            return self.route(db, path, data)

    def route(self, db, path, data):
        if self.command == "GET":
            if path == "/api/board":
                return store.board(db)
            if path == "/api/warden/queue":
                return {"reports": store.queue(db)}
            case = re.fullmatch(r"/api/incidents/([0-9]{1,12})", path)
            if case:
                return store.details(db, int(case[1]))
        else:
            if path == "/api/reports":
                return store.add_report(db, data)
            if path == "/api/track":
                return store.track(db, store.required(data, "code", 12, 12))
            decision = re.fullmatch(r"/api/warden/reports/([0-9]{1,12})/review", path)
            if decision:
                if "incident_id" not in data:
                    raise store.Problem("Choose a review decision.")
                return {"incident_id": store.review(db, int(decision[1]), data["incident_id"])}
            change = re.fullmatch(r"/api/warden/incidents/([0-9]{1,12})/updates", path)
            if change:
                store.update(db, int(change[1]), data)
                return {"ok": True}
        raise store.Problem("Page not found.", 404)

    do_GET = do_POST = handle_request


def create_server(port, db_path, demo=True):
    store.init(db_path, demo)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.hosted = False
    server.db_path = db_path
    server.warden_key = secrets.token_hex(5).upper()
    return server


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="FixOnce hostel maintenance desk")
    cli.add_argument("--db", type=Path, default=ROOT / "data" / "fixonce.sqlite3")
    cli.add_argument("--port", type=int, default=8765)
    cli.add_argument("--empty", action="store_true", help="Skip sample data when creating a new database")
    cli.add_argument("--open", action="store_true", help="Open a browser window")
    args = cli.parse_args()
    try:
        server = create_server(args.port, args.db, not args.empty)
    except OSError as exc:
        cli.exit(1, f"Could not start FixOnce: {exc}\nTry: python app.py --port 8766 --open\n")
    address = f"http://127.0.0.1:{server.server_port}"
    print(f"\n  FixOnce is running at {address}\n  Warden key: {server.warden_key}\n"
          "  Keep this window open. Press Ctrl+C to stop.\n", flush=True)
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(address)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
