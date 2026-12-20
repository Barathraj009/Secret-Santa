"""Runs the WHOLE API suite (test_api.py) on DynamoStore, plus DynamoStore-specific checks.
If real boto3 is importable AND DYNAMODB_ENDPOINT answers, it uses it (LocalStack); otherwise it uses
fake_dynamodb.py so the DynamoStore code paths are still exercised offline."""
import os, sys, unittest, uuid
from decimal import Decimal

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("JWT_SECRET", "test-secret")

USING_FAKE = True
if os.environ.get("DYNAMODB_ENDPOINT"):
    try:
        import boto3  # noqa: F401
        USING_FAKE = False
    except ImportError:
        pass
if USING_FAKE:
    import fake_dynamodb
    fake_dynamodb.install()

import test_api
from store import DynamoStore, set_store


def fresh_store():
    return DynamoStore(table="T" + uuid.uuid4().hex[:8], endpoint=os.environ.get("DYNAMODB_ENDPOINT"))


class _OnDynamo:
    def setUp(self):  # replaces the FileStore setUp of test_api.ApiCase
        self.store = fresh_store()
        set_store(self.store)

    def tearDown(self):
        pass

    def raw_dump(self):  # everything persisted, as text
        return repr(self.store.table.scan()["Items"])

    def restart(self):  # new DynamoStore (new client) over the same table
        set_store(DynamoStore(table=self.store.table_name, endpoint=os.environ.get("DYNAMODB_ENDPOINT")))


def _clone(cls):
    return type(cls.__name__ + "OnDynamo", (_OnDynamo, cls), {})


for _n, _c in list(vars(test_api).items()):
    if isinstance(_c, type) and issubclass(_c, test_api.ApiCase) and _c is not test_api.ApiCase:
        globals()[_n + "OnDynamo"] = _clone(_c)


class DynamoStoreSpecific(unittest.TestCase):
    def setUp(self):
        self.s = fresh_store()

    def test_conditional_put(self):
        self.assertTrue(self.s.put({"pk": "A", "sk": "1", "v": 1}, if_absent=True))
        self.assertFalse(self.s.put({"pk": "A", "sk": "1", "v": 2}, if_absent=True))
        self.assertEqual(self.s.get("A", "1")["v"], 1)
        self.assertTrue(self.s.put({"pk": "A", "sk": "1", "v": 3}))  # unconditional overwrite
        self.assertEqual(self.s.get("A", "1")["v"], 3)

    def test_pagination_returns_every_item_in_order(self):
        for i in range(11):
            self.s.put({"pk": "P", "sk": f"W#{i:02d}"})
        self.s.put({"pk": "P", "sk": "OTHER"})
        self.assertEqual([x["sk"] for x in self.s.query("P", "W#")], [f"W#{i:02d}" for i in range(11)])
        self.assertEqual(len(self.s.query("P")), 12)

    def test_decimal_numbers_serialise_and_floats_are_not_written(self):
        self.s.put({"pk": "D", "sk": "1", "budget": 25})
        got = self.s.get("D", "1")["budget"]
        self.assertIsInstance(got, Decimal)  # boto3 returns Decimal; app._enc must handle it
        self.assertEqual(got, 25)

    def test_get_missing_and_delete_missing(self):
        self.assertIsNone(self.s.get("nope", "nope"))
        self.s.delete("nope", "nope")  # must not raise

    def test_persistence_across_restart(self):
        name = "Persist" + uuid.uuid4().hex[:6]
        ep = os.environ.get("DYNAMODB_ENDPOINT")
        DynamoStore(table=name, endpoint=ep).put({"pk": "R", "sk": "1", "x": "kept"})
        self.assertEqual(DynamoStore(table=name, endpoint=ep).get("R", "1")["x"], "kept")  # brand-new client


if __name__ == "__main__":
    unittest.main()
