"""Run the local OLX chat in a browser."""

import argparse
import json
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from bot import ROOT, Model, Search, adapter_path, add_model_options, describe, olx_url
from listings import ListingsError, search_listings


ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/chat.js": ("chat.js", "text/javascript; charset=utf-8"),
}
CSP = (
    "default-src 'self'; img-src 'self' https://olxcdn.com https://*.olxcdn.com; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


class App:
    def __init__(self, args):
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.model_path = args.model
        self.adapter = adapter_path(args)
        self.model = None

    def predict(self, current, message):
        if self.model is None:
            self.model = Model(self.model_path, self.adapter)
        return self.model.predict(current, message)

    def chat(self, current, message):
        search = self.worker.submit(self.predict, current, message).result()
        result = {"search": asdict(search), "listings": []}
        if not search.query:
            return {**result, "status": "clarify"}

        result.update({"summary": describe(search), "url": olx_url(search)})
        try:
            result["listings"] = search_listings(search)
        except ListingsError as error:
            return {**result, "status": str(error)}
        return {**result, "status": "results" if result["listings"] else "empty"}


class ChatHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def local_request(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (
            origin is None or origin in {f"http://{host}" for host in hosts}
        )

    def send_data(self, body, media_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, status=200):
        self.send_data(json.dumps(payload, ensure_ascii=False).encode(), "application/json", status)

    def do_GET(self):
        if not self.local_request():
            self.send_json({"status": "forbidden"}, 403)
            return
        if self.path == "/api/example":
            self.send_data((ROOT / "data/example_listings.json").read_bytes(), "application/json")
        elif self.path in ASSETS:
            filename, media_type = ASSETS[self.path]
            self.send_data((ROOT / "web" / filename).read_bytes(), media_type)
        else:
            self.send_json({"status": "not_found"}, 404)

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Invalid media type")
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 8192:
            raise ValueError("Invalid body size")
        data = json.loads(self.rfile.read(size))
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
        return data

    def do_POST(self):
        if not self.local_request():
            self.send_json({"status": "forbidden"}, 403)
            return
        if self.path != "/api/chat":
            self.send_json({"status": "not_found"}, 404)
            return
        try:
            data = self.read_json()
            message = data.get("message")
            if not isinstance(message, str) or not 0 < len(message.strip()) <= 500:
                raise ValueError("Invalid message")
            current = Search.parse(json.dumps(data["search"])) if data.get("search") else Search()
            result = self.server.app.chat(current, message.strip())
        except (ValueError, TypeError):
            self.send_json({"status": "invalid_query"}, 400)
            return
        except Exception as error:
            print(f"Chat error: {type(error).__name__}", flush=True)
            self.send_json({"status": "model_error"}, 500)
            return
        self.send_json(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--no-browser", action="store_true")
    add_model_options(parser)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), ChatHandler) as server:
        server.app = App(args)
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Чат открыт на {url} · Ctrl+C — остановить", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.app.worker.shutdown()


if __name__ == "__main__":
    main()
