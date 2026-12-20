"""Business logic for Secret Santa, Sorted. Every function takes the store (`db`) explicitly."""
import re, secrets, uuid
from datetime import date, datetime, timezone

from assignment import AssignmentError, assign, reassign
from security import hash_password, make_token, verify_password

MAX_PARTICIPANTS, MAX_WISHES, MIN_TO_DRAW = 50, 20, 3
EMAIL_RE = re.compile(r"^[^@\s#|]+@[^@\s#|]+\.[^@\s#|]+$")
URL_RE = re.compile(r"^https?://\S+$", re.I)
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_DUMMY_HASH = None


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


# ---------- validation helpers ----------
def text(body, key, hi=100, required=True):
    v = body.get(key, "")
    v = "" if v is None else v
    if not isinstance(v, str):
        raise ApiError(400, f"{key} must be text")
    v = v.strip()
    if required and not v:
        raise ApiError(400, f"{key} is required")
    if len(v) > hi:
        raise ApiError(400, f"{key} must be at most {hi} characters")
    return v


def check_password(pw):
    if not isinstance(pw, str) or not (8 <= len(pw) <= 128) or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise ApiError(400, "Password must be 8-128 characters and include a letter and a number")
    return pw


def whole(body, key, lo, hi):
    try:
        if isinstance(body.get(key), bool):
            raise ValueError
        n = int(str(body.get(key)).strip())
    except ValueError:
        raise ApiError(400, f"{key} must be a whole number")
    if not lo <= n <= hi:
        raise ApiError(400, f"{key} must be between {lo} and {hi}")
    return n


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id():
    return uuid.uuid4().hex[:16]


def public_user(u):
    return {"id": u["id"], "name": u["name"], "email": u["email"], "createdAt": u["createdAt"]}


# ---------- auth & profile ----------
def register(db, body):
    name, email = text(body, "name", 60), text(body, "email", 120).lower()
    if not EMAIL_RE.match(email):
        raise ApiError(400, "Enter a valid email address")
    pw = check_password(body.get("password"))
    uid = new_id()
    if not db.put({"pk": f"EMAIL#{email}", "sk": "EMAIL", "userId": uid}, if_absent=True):
        raise ApiError(409, "That email is already registered")
    user = {"pk": f"USER#{uid}", "sk": "PROFILE", "id": uid, "name": name, "email": email,
            "passwordHash": hash_password(pw), "createdAt": now()}
    db.put(user)
    return {"token": make_token(uid), "user": public_user(user)}


def login(db, body):
    global _DUMMY_HASH
    email, pw = text(body, "email", 120).lower(), body.get("password")
    ref = db.get(f"EMAIL#{email}", "EMAIL")
    user = db.get(f"USER#{ref['userId']}", "PROFILE") if ref else None
    if not user:
        _DUMMY_HASH = _DUMMY_HASH or hash_password("dummy-password-1")
        verify_password(str(pw), _DUMMY_HASH)  # equalise timing
    if not user or not isinstance(pw, str) or not verify_password(pw, user["passwordHash"]):
        raise ApiError(401, "Invalid email or password")
    return {"token": make_token(user["id"]), "user": public_user(user)}


def update_profile(db, user, body):
    user = dict(user)
    if "name" in body:
        user["name"] = text(body, "name", 60)
    if body.get("newPassword"):
        if not verify_password(str(body.get("currentPassword", "")), user["passwordHash"]):
            raise ApiError(403, "Current password is incorrect")
        user["passwordHash"] = hash_password(check_password(body["newPassword"]))
    db.put(user)
    for ref in db.query(f"USER#{user['id']}", "EVENT#"):  # keep denormalised names in sync
        m = db.get(f"EVENT#{ref['eventId']}", f"MEMBER#{user['id']}")
        if m:
            m["name"] = user["name"]
            db.put(m)
    return {"user": public_user(user)}


# ---------- events ----------
def _event(db, eid):
    m = db.get(f"EVENT#{eid}", "META")
    if not m:
        raise ApiError(404, "Event not found")
    return m


def _members(db, eid):
    return {m["userId"]: m for m in db.query(f"EVENT#{eid}", "MEMBER#")}


def _require_member(db, eid, user):
    meta = _event(db, eid)
    if not db.get(f"EVENT#{eid}", f"MEMBER#{user['id']}"):
        raise ApiError(404, "Event not found")  # do not reveal events to non-members
    return meta


def _require_organizer(db, eid, user):
    meta = _require_member(db, eid, user)
    if meta["organizerId"] != user["id"]:
        raise ApiError(403, "Only the organizer can do this")
    return meta


def _view(meta, uid):
    return {k: meta[k] for k in ("id", "name", "description", "budget", "exchangeDate", "status", "code", "organizerId", "createdAt")} | {"isOrganizer": meta["organizerId"] == uid}


def _add_member(db, eid, user, role):
    db.put({"pk": f"EVENT#{eid}", "sk": f"MEMBER#{user['id']}", "userId": user["id"], "name": user["name"], "role": role, "joinedAt": now()})
    db.put({"pk": f"USER#{user['id']}", "sk": f"EVENT#{eid}", "eventId": eid})


def create_event(db, user, body):
    name, desc = text(body, "name", 80), text(body, "description", 500, required=False)
    budget = whole(body, "budget", 1, 10000)
    d = text(body, "exchangeDate", 10)
    try:
        when = datetime.strptime(d, "%Y-%m-%d").date()
    except ValueError:
        raise ApiError(400, "exchangeDate must be YYYY-MM-DD")
    if when < date.today():
        raise ApiError(400, "Exchange date cannot be in the past")
    eid = new_id()
    for _ in range(10):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if db.put({"pk": f"CODE#{code}", "sk": "CODE", "eventId": eid}, if_absent=True):
            break
    else:
        raise ApiError(500, "Could not allocate an invitation code")
    meta = {"pk": f"EVENT#{eid}", "sk": "META", "id": eid, "name": name, "description": desc, "budget": budget,
            "exchangeDate": d, "code": code, "organizerId": user["id"], "status": "open", "createdAt": now()}
    db.put(meta)
    _add_member(db, eid, user, "organizer")
    return {"event": _view(meta, user["id"])}


def list_events(db, user):
    out = []
    for ref in db.query(f"USER#{user['id']}", "EVENT#"):
        meta = db.get(f"EVENT#{ref['eventId']}", "META")
        if meta:
            out.append(_view(meta, user["id"]) | {"participantCount": len(_members(db, meta["id"])),
                       "assignmentStatus": "assigned" if meta["status"] != "open" else "not drawn"})
    return {"events": sorted(out, key=lambda e: e["exchangeDate"])}


def _restrictions(db, eid):
    return [(r["a"], r["b"]) for r in db.query(f"EVENT#{eid}", "RESTRICT#")]


def get_event(db, user, eid):
    meta = _require_member(db, eid, user)
    members = _members(db, eid)
    res = {"event": _view(meta, user["id"]),
           "participants": [{"id": u, "name": m["name"], "isOrganizer": u == meta["organizerId"]} for u, m in members.items()],
           "assignmentStatus": "assigned" if meta["status"] != "open" else "not drawn"}
    if meta["organizerId"] == user["id"]:
        res["restrictions"] = [{"a": a, "b": b, "aName": members[a]["name"], "bName": members[b]["name"]}
                               for a, b in _restrictions(db, eid) if a in members and b in members]
    return res


def join_event(db, user, body):
    code = text(body, "code", 12).upper()
    ref = db.get(f"CODE#{code}", "CODE")
    if not ref:
        raise ApiError(404, "Invitation code not found")
    eid = ref["eventId"]
    meta = _event(db, eid)
    members = _members(db, eid)
    if user["id"] in members:
        return {"event": _view(meta, user["id"]), "alreadyJoined": True}
    if meta["status"] != "open":
        raise ApiError(409, "The draw has already happened; this event is closed to new participants")
    if len(members) >= MAX_PARTICIPANTS:
        raise ApiError(409, "This event is full")
    _add_member(db, eid, user, "participant")
    return {"event": _view(meta, user["id"])}


def add_restriction(db, user, eid, body):
    meta = _require_organizer(db, eid, user)
    if meta["status"] != "open":
        raise ApiError(409, "Restrictions can only be added before the draw")
    a, b = sorted([text(body, "a", 40), text(body, "b", 40)])
    members = _members(db, eid)
    if a == b:
        raise ApiError(400, "Pick two different participants")
    if a not in members or b not in members:
        raise ApiError(400, "Both people must be participants")
    db.put({"pk": f"EVENT#{eid}", "sk": f"RESTRICT#{a}#{b}", "a": a, "b": b})
    return {"restriction": {"a": a, "b": b}}


def remove_restriction(db, user, eid, pair):
    _require_organizer(db, eid, user)
    a, _, b = pair.partition("_")
    db.delete(f"EVENT#{eid}", f"RESTRICT#{a}#{b}")
    return {"removed": True}


def draw(db, user, eid):
    meta = _require_organizer(db, eid, user)
    if meta["status"] != "open":
        raise ApiError(409, "The draw has already been made")
    ids = list(_members(db, eid))
    if len(ids) < MIN_TO_DRAW:
        raise ApiError(400, f"At least {MIN_TO_DRAW} participants are needed to draw")
    try:
        result = assign(ids, _restrictions(db, eid))  # validated inside before anything is saved
    except AssignmentError as e:
        raise ApiError(409, str(e))
    for giver, recipient in result.items():
        db.put({"pk": f"EVENT#{eid}", "sk": f"ASSIGN#{giver}", "giverId": giver, "recipientId": recipient})
    meta.update(status="drawn", drawnAt=now())
    db.put(meta)
    return {"event": _view(meta, user["id"]), "assigned": len(result)}


def set_status(db, user, eid, body):
    meta = _require_organizer(db, eid, user)
    if text(body, "status", 20) != "completed" or meta["status"] != "drawn":
        raise ApiError(409, "Only a drawn event can be marked completed")
    meta["status"] = "completed"
    db.put(meta)
    return {"event": _view(meta, user["id"])}


def delete_event(db, user, eid):
    meta = _require_organizer(db, eid, user)
    for uid in _members(db, eid):
        db.delete(f"USER#{uid}", f"EVENT#{eid}")
    for item in db.query(f"EVENT#{eid}"):
        db.delete(item["pk"], item["sk"])
    db.delete(f"CODE#{meta['code']}", "CODE")
    return {"deleted": True}


def remove_participant(db, user, eid, target):
    """Self-withdrawal, or organizer removal. After a draw this performs a validated reassignment."""
    meta = _require_member(db, eid, user)
    if target != user["id"] and meta["organizerId"] != user["id"]:
        raise ApiError(403, "Only the organizer can remove other participants")
    if target == meta["organizerId"]:
        raise ApiError(400, "The organizer cannot leave; delete the event instead")
    if meta["status"] == "completed":
        raise ApiError(409, "This event is completed")
    members = _members(db, eid)
    if target not in members:
        raise ApiError(404, "Participant not found")
    remaining = [u for u in members if u != target]
    pairs = [(a, b) for a, b in _restrictions(db, eid) if target not in (a, b)]
    drawn = meta["status"] == "drawn"
    current = {a["giverId"]: a["recipientId"] for a in db.query(f"EVENT#{eid}", "ASSIGN#")}
    new = None
    if drawn and len(remaining) >= 2:
        try:
            new = reassign(current, remaining, pairs)  # validated BEFORE any write
        except AssignmentError as e:
            raise ApiError(409, str(e))
    # --- commit ---
    db.delete(f"EVENT#{eid}", f"MEMBER#{target}")
    db.delete(f"USER#{target}", f"EVENT#{eid}")
    for w in db.query(f"EVENT#{eid}", f"WISH#{target}#"):
        db.delete(w["pk"], w["sk"])
    for a, b in _restrictions(db, eid):
        if target in (a, b):
            db.delete(f"EVENT#{eid}", f"RESTRICT#{a}#{b}")
    out = {"removed": target, "reassigned": False, "preserved": 0, "changed": 0, "drawReset": False}
    if drawn:
        for giver in current:
            if giver not in (new or {}):
                db.delete(f"EVENT#{eid}", f"ASSIGN#{giver}")
        if new is None:
            meta["status"] = "open"
            db.put(meta)
            out["drawReset"] = True
        else:
            for giver, rec in new.items():
                if current.get(giver) != rec:
                    db.put({"pk": f"EVENT#{eid}", "sk": f"ASSIGN#{giver}", "giverId": giver, "recipientId": rec})
            same = sum(1 for g, r in new.items() if current.get(g) == r)
            out.update(reassigned=True, preserved=same, changed=len(new) - same)
    return out


# ---------- private reveal & wishlists ----------
def _wish_view(w):
    return {k: w.get(k, "") for k in ("id", "title", "description", "url")}


def get_assignment(db, user, eid):
    meta = _require_member(db, eid, user)
    if meta["status"] == "open":
        raise ApiError(409, "The draw has not happened yet")
    a = db.get(f"EVENT#{eid}", f"ASSIGN#{user['id']}")  # always the caller's own record
    rec = db.get(f"EVENT#{eid}", f"MEMBER#{a['recipientId']}") if a else None
    if not rec:
        raise ApiError(404, "You have no assignment")
    wishes = db.query(f"EVENT#{eid}", f"WISH#{rec['userId']}#")
    return {"recipient": {"id": rec["userId"], "name": rec["name"]}, "wishlist": [_wish_view(w) for w in wishes],
            "budget": meta["budget"], "exchangeDate": meta["exchangeDate"]}


def list_wishes(db, user, eid):
    _require_member(db, eid, user)
    return {"wishlist": [_wish_view(w) for w in db.query(f"EVENT#{eid}", f"WISH#{user['id']}#")]}


def _wish_fields(body):
    url = text(body, "url", 500, required=False)
    if url and not URL_RE.match(url):
        raise ApiError(400, "Link must start with http:// or https://")
    return {"title": text(body, "title", 100), "description": text(body, "description", 500, required=False), "url": url}


def add_wish(db, user, eid, body):
    _require_member(db, eid, user)
    fields = _wish_fields(body)
    if len(db.query(f"EVENT#{eid}", f"WISH#{user['id']}#")) >= MAX_WISHES:
        raise ApiError(409, f"You can add up to {MAX_WISHES} ideas")
    wid = new_id()
    item = {"pk": f"EVENT#{eid}", "sk": f"WISH#{user['id']}#{wid}", "id": wid, "createdAt": now(), **fields}
    db.put(item)
    return {"item": _wish_view(item)}


def update_wish(db, user, eid, wid, body):
    _require_member(db, eid, user)
    item = db.get(f"EVENT#{eid}", f"WISH#{user['id']}#{wid}")  # key includes caller id => own items only
    if not item:
        raise ApiError(404, "Gift idea not found")
    item.update(_wish_fields(body))
    db.put(item)
    return {"item": _wish_view(item)}


def delete_wish(db, user, eid, wid):
    _require_member(db, eid, user)
    if not db.get(f"EVENT#{eid}", f"WISH#{user['id']}#{wid}"):
        raise ApiError(404, "Gift idea not found")
    db.delete(f"EVENT#{eid}", f"WISH#{user['id']}#{wid}")
    return {"deleted": True}
