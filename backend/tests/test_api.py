import json, os, sys, tempfile, unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["JWT_SECRET"] = "test-secret"
import app
from store import FileStore, set_store

PW = "Passw0rd1"


class ApiCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "db.json")
        set_store(FileStore(self.path))

    def tearDown(self):
        self.tmp.cleanup()

    def raw_dump(self):  # everything persisted, as text (used to prove no plaintext secrets are stored)
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def restart(self):  # simulate a server restart: new store object over the same persisted data
        set_store(FileStore(self.path))

    def call(self, method, path, body=None, token=None):
        ev = {"rawPath": path, "body": json.dumps(body) if body is not None else "",
              "headers": {"Authorization": f"Bearer {token}"} if token else {},
              "requestContext": {"http": {"method": method}}}
        r = app.handler(ev, None)
        return r["statusCode"], (json.loads(r["body"]) if r["body"] else None)

    def ok(self, *a, **k):
        status, data = self.call(*a, **k)
        self.assertLess(status, 300, f"{a} -> {status} {data}")
        return data

    def signup(self, name):
        d = self.ok("POST", "/auth/register", {"name": name, "email": f"{name.lower()}@t.io", "password": PW})
        return d["token"], d["user"]["id"]

    _seq = 0

    def make_event(self, n=5):
        ApiCase._seq += 1
        users = [self.signup(f"U{ApiCase._seq}x{i}") for i in range(n)]
        tomorrow = str(date.today() + timedelta(days=1))
        ev = self.ok("POST", "/events", {"name": "Xmas", "budget": 30, "exchangeDate": tomorrow}, users[0][0])["event"]
        for t, _ in users[1:]:
            self.ok("POST", "/events/join", {"code": ev["code"]}, t)
        return ev, users


class AuthTests(ApiCase):
    def test_register_login_profile(self):
        t, _ = self.signup("Ann")
        self.assertEqual(self.call("POST", "/auth/register", {"name": "A", "email": "ann@t.io", "password": PW})[0], 409)
        self.assertEqual(self.call("POST", "/auth/register", {"name": "B", "email": "b@t.io", "password": "short"})[0], 400)
        self.assertEqual(self.call("POST", "/auth/register", {"name": "B", "email": "nope", "password": PW})[0], 400)
        self.assertEqual(self.call("POST", "/auth/login", {"email": "ann@t.io", "password": "wrong-pass1"})[0], 401)
        d = self.ok("POST", "/auth/login", {"email": "ann@t.io", "password": PW})
        me = self.ok("GET", "/me", token=d["token"])["user"]
        self.assertEqual(me["name"], "Ann")
        self.assertNotIn("passwordHash", json.dumps(me))
        self.ok("PUT", "/me", {"name": "Annie"}, d["token"])
        self.assertEqual(self.call("PUT", "/me", {"newPassword": "Newpass123", "currentPassword": "bad"}, d["token"])[0], 403)
        self.ok("PUT", "/me", {"newPassword": "Newpass123", "currentPassword": PW}, d["token"])
        self.ok("POST", "/auth/login", {"email": "ann@t.io", "password": "Newpass123"})

    def test_password_is_hashed_and_tokens_checked(self):
        t, _ = self.signup("Zed")
        self.assertNotIn(PW, self.raw_dump())
        self.assertEqual(self.call("GET", "/me")[0], 401)
        self.assertEqual(self.call("GET", "/me", token=t[:-3] + "abc")[0], 401)
        self.assertEqual(self.call("GET", "/events", token="garbage")[0], 401)


class EventTests(ApiCase):
    def test_create_join_and_validation(self):
        ev, users = self.make_event(3)
        detail = self.ok("GET", f"/events/{ev['id']}", token=users[1][0])
        self.assertEqual(len(detail["participants"]), 3)
        self.assertNotIn("restrictions", detail)  # organizer-only
        self.assertEqual(self.call("POST", "/events/join", {"code": "ZZZZZZ"}, users[1][0])[0], 404)
        self.assertTrue(self.ok("POST", "/events/join", {"code": ev["code"]}, users[1][0])["alreadyJoined"])
        bad = {"name": "x", "budget": 0, "exchangeDate": str(date.today())}
        self.assertEqual(self.call("POST", "/events", bad, users[0][0])[0], 400)
        bad = {"name": "x", "budget": 5, "exchangeDate": "2001-01-01"}
        self.assertEqual(self.call("POST", "/events", bad, users[0][0])[0], 400)
        listing = self.ok("GET", "/events", token=users[2][0])["events"]
        self.assertEqual(listing[0]["participantCount"], 3)
        outsider, _ = self.signup("Out")
        self.assertEqual(self.call("GET", f"/events/{ev['id']}", token=outsider)[0], 404)

    def test_wishlist_crud_and_validation(self):
        ev, users = self.make_event(3)
        t = users[1][0]
        item = self.ok("POST", f"/events/{ev['id']}/wishlist", {"title": "Book", "description": "SciFi", "url": "https://x.io/b"}, t)["item"]
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/wishlist", {"title": "Bad", "url": "javascript:alert(1)"}, t)[0], 400)
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/wishlist", {"title": ""}, t)[0], 400)
        self.ok("PUT", f"/events/{ev['id']}/wishlist/{item['id']}", {"title": "Better book"}, t)
        self.assertEqual(self.ok("GET", f"/events/{ev['id']}/wishlist", token=t)["wishlist"][0]["title"], "Better book")
        # another participant cannot edit/delete it, and doesn't see it in their own list
        other = users[2][0]
        self.assertEqual(self.call("PUT", f"/events/{ev['id']}/wishlist/{item['id']}", {"title": "hack"}, other)[0], 404)
        self.assertEqual(self.call("DELETE", f"/events/{ev['id']}/wishlist/{item['id']}", token=other)[0], 404)
        self.assertEqual(self.ok("GET", f"/events/{ev['id']}/wishlist", token=other)["wishlist"], [])
        self.ok("DELETE", f"/events/{ev['id']}/wishlist/{item['id']}", token=t)
        self.assertEqual(self.ok("GET", f"/events/{ev['id']}/wishlist", token=t)["wishlist"], [])


class DrawTests(ApiCase):
    def drawn_event(self, n=6, restrict=()):
        ev, users = self.make_event(n)
        for i, (a, b) in enumerate(restrict):
            self.ok("POST", f"/events/{ev['id']}/restrictions", {"a": users[a][1], "b": users[b][1]}, users[0][0])
        self.ok("POST", f"/events/{ev['id']}/draw", token=users[0][0])
        return ev, users

    def reveal_all(self, ev, users):
        return {uid: self.ok("GET", f"/events/{ev['id']}/assignment", token=t)["recipient"]["id"] for t, uid in users}

    def test_draw_rules_and_validity(self):
        ev, users = self.make_event(2)
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/draw", token=users[0][0])[0], 400)  # needs 3+
        ev, users = self.make_event(6)
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/draw", token=users[1][0])[0], 403)  # organizer only
        restrict = [(0, 1), (2, 3), (4, 5)]
        for a, b in restrict:
            self.ok("POST", f"/events/{ev['id']}/restrictions", {"a": users[a][1], "b": users[b][1]}, users[0][0])
        self.ok("POST", f"/events/{ev['id']}/draw", token=users[0][0])
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/draw", token=users[0][0])[0], 409)
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/restrictions", {"a": users[0][1], "b": users[2][1]}, users[0][0])[0], 409)
        got = self.reveal_all(ev, users)
        ids = [u for _, u in users]
        self.assertEqual(sorted(got.values()), sorted(ids))  # no duplicates, everyone receives once
        self.assertTrue(all(g != r for g, r in got.items()))  # no self-assignment
        for a, b in restrict:
            self.assertNotEqual(got[users[a][1]], users[b][1])
            self.assertNotEqual(got[users[b][1]], users[a][1])

    def test_impossible_restrictions_reported_and_nothing_saved(self):
        ev, users = self.make_event(3)
        for b in (1, 2):
            self.ok("POST", f"/events/{ev['id']}/restrictions", {"a": users[0][1], "b": users[b][1]}, users[0][0])
        status, data = self.call("POST", f"/events/{ev['id']}/draw", token=users[0][0])
        self.assertEqual(status, 409)
        self.assertEqual(self.ok("GET", f"/events/{ev['id']}", token=users[0][0])["event"]["status"], "open")

    def test_assignments_are_private(self):
        ev, users = self.drawn_event(5)
        t0, t1 = users[0][0], users[1][0]
        for t, _ in users:
            body = json.dumps(self.ok("GET", f"/events/{ev['id']}", token=t)) + json.dumps(self.ok("GET", "/events", token=t))
            self.assertNotIn("recipientId", body)
            self.assertNotIn("ASSIGN", body)
        a0 = self.ok("GET", f"/events/{ev['id']}/assignment", token=t0)
        self.assertEqual(set(a0), {"recipient", "wishlist", "budget", "exchangeDate"})  # only caller's own recipient
        self.assertEqual(self.call("GET", f"/events/{ev['id']}/assignment", token=self.signup("Spy")[0])[0], 404)
        # wishlist visibility: only the Santa sees a recipient's list
        rec_id = a0["recipient"]["id"]
        rec_token = next(t for t, u in users if u == rec_id)
        self.ok("POST", f"/events/{ev['id']}/wishlist", {"title": "Secret gadget"}, rec_token)
        self.assertEqual(self.ok("GET", f"/events/{ev['id']}/assignment", token=t0)["wishlist"][0]["title"], "Secret gadget")
        others = [t for t, u in users if u not in (rec_id,) and t != rec_token]
        santas = {u: self.ok("GET", f"/events/{ev['id']}/assignment", token=t)["recipient"]["id"] for t, u in users}
        for t, u in users:
            if santas[u] != rec_id:
                self.assertEqual(self.ok("GET", f"/events/{ev['id']}/assignment", token=t)["wishlist"], [])

    def test_reveal_before_draw_blocked(self):
        ev, users = self.make_event(3)
        self.assertEqual(self.call("GET", f"/events/{ev['id']}/assignment", token=users[1][0])[0], 409)

    def test_late_dropout_reassigns_validly(self):
        restrict = [(0, 1), (2, 3)]
        ev, users = self.drawn_event(6, restrict)
        before = self.reveal_all(ev, users)
        leaver_token, leaver_id = users[3]
        out = self.ok("DELETE", f"/events/{ev['id']}/participants/{leaver_id}", token=leaver_token)
        self.assertTrue(out["reassigned"])
        self.assertGreaterEqual(out["preserved"], 2)
        self.assertEqual(out["preserved"] + out["changed"], 5)
        remaining = [u for u in users if u[1] != leaver_id]
        after = self.reveal_all(ev, remaining)
        ids = [u for _, u in remaining]
        self.assertEqual(sorted(after.values()), sorted(ids))
        self.assertTrue(all(g != r for g, r in after.items()))
        self.assertNotEqual(after[users[2][1]], leaver_id)
        self.assertEqual(self.call("GET", f"/events/{ev['id']}", token=leaver_token)[0], 404)  # lost access
        self.assertEqual(len(self.ok("GET", f"/events/{ev['id']}", token=users[0][0])["participants"]), 5)
        unaffected = [g for g in after if before[g] != leaver_id]
        self.assertLessEqual(len([g for g in unaffected if after[g] != before[g]]), 2)

    def test_dropout_permissions_and_organizer_removal(self):
        ev, users = self.drawn_event(5)
        self.assertEqual(self.call("DELETE", f"/events/{ev['id']}/participants/{users[2][1]}", token=users[1][0])[0], 403)
        self.assertEqual(self.call("DELETE", f"/events/{ev['id']}/participants/{users[0][1]}", token=users[0][0])[0], 400)
        self.ok("DELETE", f"/events/{ev['id']}/participants/{users[2][1]}", token=users[0][0])  # organizer removes
        self.assertEqual(len(self.ok("GET", f"/events/{ev['id']}", token=users[0][0])["participants"]), 4)

    def test_dropout_before_draw_and_draw_reset_when_too_few(self):
        ev, users = self.make_event(3)
        self.ok("DELETE", f"/events/{ev['id']}/participants/{users[2][1]}", token=users[2][0])
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/draw", token=users[0][0])[0], 400)
        ev, users = self.drawn_event(3)
        self.ok("DELETE", f"/events/{ev['id']}/participants/{users[2][1]}", token=users[2][0])  # 2 remain: reciprocal pair
        got = self.reveal_all(ev, users[:2])
        self.assertEqual(got[users[0][1]], users[1][1])

    def test_failed_reassignment_changes_nothing(self):
        ev, users = self.drawn_event(4, [(0, 1)])
        before = self.reveal_all(ev, users)
        status, _ = self.call("DELETE", f"/events/{ev['id']}/participants/{users[3][1]}", token=users[3][0])
        self.assertEqual(status, 409)  # 3 left with a restriction among them: no valid draw
        self.assertEqual(self.reveal_all(ev, users), before)
        # lifting the restriction lets the dropout proceed
        self.ok("DELETE", f"/events/{ev['id']}/restrictions/{'_'.join(sorted([users[0][1], users[1][1]]))}", token=users[0][0])
        self.ok("DELETE", f"/events/{ev['id']}/participants/{users[3][1]}", token=users[3][0])

    def test_complete_and_delete_event(self):
        ev, users = self.drawn_event(4)
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/status", {"status": "completed"}, users[1][0])[0], 403)
        self.ok("POST", f"/events/{ev['id']}/status", {"status": "completed"}, users[0][0])
        self.assertEqual(self.call("POST", f"/events/{ev['id']}/status", {"status": "completed"}, users[0][0])[0], 409)
        self.ok("DELETE", f"/events/{ev['id']}", token=users[0][0])
        self.assertEqual(self.ok("GET", "/events", token=users[1][0])["events"], [])
        self.assertEqual(self.call("POST", "/events/join", {"code": ev["code"]}, users[1][0])[0], 404)


class PersistenceTests(ApiCase):
    def test_data_survives_restart(self):
        ev, users = self.make_event(4)
        self.ok("POST", f"/events/{ev['id']}/wishlist", {"title": "Mug"}, users[1][0])
        self.ok("POST", f"/events/{ev['id']}/draw", token=users[0][0])
        before = {u: self.ok("GET", f"/events/{ev['id']}/assignment", token=t)["recipient"]["id"] for t, u in users}
        self.restart()  # brand-new store object reading the persisted data
        self.ok("POST", "/auth/login", {"email": "u%dx0@t.io" % ApiCase._seq, "password": PW})
        after = {u: self.ok("GET", f"/events/{ev['id']}/assignment", token=t)["recipient"]["id"] for t, u in users}
        self.assertEqual(before, after)
        self.assertEqual(self.ok("GET", f"/events/{ev['id']}/wishlist", token=users[1][0])["wishlist"][0]["title"], "Mug")


class MiscTests(ApiCase):
    def test_bad_input_and_routes(self):
        self.assertEqual(self.call("GET", "/nope")[0], 404)
        self.assertEqual(self.call("PATCH", "/me")[0], 405)
        r = app.handler({"rawPath": "/auth/login", "body": "{bad", "requestContext": {"http": {"method": "POST"}}})
        self.assertEqual(r["statusCode"], 400)
        self.assertEqual(app.handler({"rawPath": "/me", "requestContext": {"http": {"method": "OPTIONS"}}})["statusCode"], 204)

    def test_seed_demo_data(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        import init_db
        from store import get_store
        init_db.seed(get_store())
        d = self.ok("POST", "/auth/login", {"email": "alice@demo.test", "password": PW})
        ev = self.ok("GET", "/events", token=d["token"])["events"][0]
        self.assertEqual(ev["participantCount"], 5)


if __name__ == "__main__":
    unittest.main()
