"""Password hashing (PBKDF2-SHA256) and signed session tokens (HS256 JWT) using only the stdlib."""
import base64, hashlib, hmac, json, os, time

ITERATIONS = 210_000
TOKEN_TTL = 12 * 3600


def hash_password(password):
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password, stored):
    try:
        _, iters, salt, dk = stored.split("$")
        cand = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iters))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(cand.hex(), dk)


def _b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(msg):
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured")
    return _b64(hmac.new(secret.encode(), msg.encode(), hashlib.sha256).digest())


def make_token(user_id, ttl=TOKEN_TTL):
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps({"sub": user_id, "exp": int(time.time()) + ttl}).encode())
    return f"{head}.{body}.{_sign(head + '.' + body)}"


def read_token(token):
    """Return the user id for a valid, unexpired token, else None."""
    try:
        head, body, sig = token.split(".")
        if not hmac.compare_digest(sig, _sign(head + "." + body)):
            return None
        payload = json.loads(_unb64(body))
        return payload["sub"] if payload["exp"] > time.time() else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
