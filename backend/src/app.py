"""AWS Lambda entry point (API Gateway HTTP API, payload v2). One router, JWT auth, CORS."""
import base64, json, logging, os, re, traceback
from decimal import Decimal

import service as S
from security import read_token
from store import get_store

log = logging.getLogger()
log.setLevel(logging.INFO)

ID = r"([A-Za-z0-9]{1,40})"
ROUTES = [  # (method, path regex, needs auth, fn(db, user, body, *path_params))
    ("POST", r"/auth/register", False, lambda db, u, b: S.register(db, b)),
    ("POST", r"/auth/login", False, lambda db, u, b: S.login(db, b)),
    ("GET", r"/me", True, lambda db, u, b: {"user": S.public_user(u)}),
    ("PUT", r"/me", True, lambda db, u, b: S.update_profile(db, u, b)),
    ("GET", r"/events", True, lambda db, u, b: S.list_events(db, u)),
    ("POST", r"/events", True, lambda db, u, b: S.create_event(db, u, b)),
    ("POST", r"/events/join", True, lambda db, u, b: S.join_event(db, u, b)),
    ("GET", rf"/events/{ID}", True, lambda db, u, b, e: S.get_event(db, u, e)),
    ("DELETE", rf"/events/{ID}", True, lambda db, u, b, e: S.delete_event(db, u, e)),
    ("POST", rf"/events/{ID}/draw", True, lambda db, u, b, e: S.draw(db, u, e)),
    ("POST", rf"/events/{ID}/status", True, lambda db, u, b, e: S.set_status(db, u, e, b)),
    ("POST", rf"/events/{ID}/restrictions", True, lambda db, u, b, e: S.add_restriction(db, u, e, b)),
    ("DELETE", rf"/events/{ID}/restrictions/([A-Za-z0-9_]{{3,90}})", True, lambda db, u, b, e, p: S.remove_restriction(db, u, e, p)),
    ("DELETE", rf"/events/{ID}/participants/{ID}", True, lambda db, u, b, e, t: S.remove_participant(db, u, e, t)),
    ("GET", rf"/events/{ID}/assignment", True, lambda db, u, b, e: S.get_assignment(db, u, e)),
    ("GET", rf"/events/{ID}/wishlist", True, lambda db, u, b, e: S.list_wishes(db, u, e)),
    ("POST", rf"/events/{ID}/wishlist", True, lambda db, u, b, e: S.add_wish(db, u, e, b)),
    ("PUT", rf"/events/{ID}/wishlist/{ID}", True, lambda db, u, b, e, w: S.update_wish(db, u, e, w, b)),
    ("DELETE", rf"/events/{ID}/wishlist/{ID}", True, lambda db, u, b, e, w: S.delete_wish(db, u, e, w)),
]


def _enc(o):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    raise TypeError(type(o))


def _resp(status, payload=None):
    return {"statusCode": status, "body": "" if payload is None else json.dumps(payload, default=_enc),
            "headers": {"Content-Type": "application/json",
                        "Access-Control-Allow-Origin": os.environ.get("CORS_ORIGIN", "*"),
                        "Access-Control-Allow-Headers": "Content-Type,Authorization",
                        "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
                        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}}


def handler(event, context=None):
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method", event.get("httpMethod", "GET")).upper()
    path = (event.get("rawPath") or event.get("path") or "/").rstrip("/") or "/"
    if method == "OPTIONS":
        return _resp(204)
    try:
        raw = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode()
        try:
            body = json.loads(raw)
        except ValueError:
            raise S.ApiError(400, "Request body must be valid JSON")
        if not isinstance(body, dict):
            raise S.ApiError(400, "Request body must be a JSON object")
        headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
        db, matched = get_store(), False
        for m, pattern, needs_auth, fn in ROUTES:
            hit = re.fullmatch(pattern, path)
            if not hit:
                continue
            matched = True
            if m != method:
                continue
            user = None
            if needs_auth:
                token = headers.get("authorization", "")[7:] if headers.get("authorization", "").lower().startswith("bearer ") else ""
                uid = read_token(token)
                user = db.get(f"USER#{uid}", "PROFILE") if uid else None
                if not user:
                    raise S.ApiError(401, "Please sign in")
            return _resp(200 if method != "POST" or path not in ("/events",) else 201, fn(db, user, body, *hit.groups()))
        raise S.ApiError(405 if matched else 404, "Method not allowed" if matched else "Not found")
    except S.ApiError as e:
        return _resp(e.status, {"error": e.message})
    except Exception:  # never leak internals
        log.error(traceback.format_exc())
        return _resp(500, {"error": "Something went wrong"})
