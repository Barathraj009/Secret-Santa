"""Local HTTP adapter around the SAME Lambda handler (app.handler). Not an API Gateway emulator:
use `sam local start-api` for that. Usage: python local_server.py  (port 3001)"""
import json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))


def load_env():
    for p in (os.path.join(HERE, "..", ".env"), os.path.join(HERE, ".env")):
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    v = v.split(" #", 1)[0].split("\t#", 1)[0].strip().strip("\"'")  # drop inline comments and quotes
                    os.environ.setdefault(k.strip(), v)


load_env()
if not os.environ.get("JWT_SECRET"):
    os.environ["JWT_SECRET"] = "dev-only-secret-change-me"
    print("WARNING: JWT_SECRET not set; using an insecure development secret")
os.environ.setdefault("LOCAL_DB_FILE", os.path.join(HERE, ".local", "db.json"))

import app  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def _run(self):
        n = int(self.headers.get("Content-Length") or 0)
        url = urlparse(self.path)
        event = {"rawPath": url.path, "headers": dict(self.headers), "body": self.rfile.read(n).decode() if n else "",
                 "requestContext": {"http": {"method": self.command}}}
        r = app.handler(event, None)
        data = r["body"].encode()
        self.send_response(r["statusCode"])
        for k, v in r["headers"].items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_DELETE = do_OPTIONS = _run

    def log_message(self, fmt, *args):
        print(f"{self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")


if __name__ == "__main__":
    if os.environ.get("STORE_BACKEND", "dynamodb") == "dynamodb":
        import init_db
        init_db.ensure_table()
    port = int(os.environ.get("PORT", "3001"))
    print(f"API on http://localhost:{port}  (store: {os.environ.get('STORE_BACKEND', 'dynamodb')})")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
