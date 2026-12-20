"""Create the DynamoDB table (LocalStack/AWS) and optionally load demo data.
  python init_db.py            # create table only
  python init_db.py --seed     # also create demo users + a demo event
Demo logins: alice@demo.test / bob@demo.test / carol@demo.test / dave@demo.test / erin@demo.test, password Passw0rd1"""
import os, sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))
sys.path.insert(0, HERE)


def ensure_table():
    import local_server  # noqa: F401  (loads .env)
    import boto3
    from store import TABLE_DEFAULT
    kw = {"endpoint_url": os.environ["DYNAMODB_ENDPOINT"]} if os.environ.get("DYNAMODB_ENDPOINT") else {}
    ddb = boto3.client("dynamodb", region_name=os.environ.get("AWS_REGION", "us-east-1"), **kw)
    name = os.environ.get("TABLE_NAME", TABLE_DEFAULT)
    try:
        ddb.describe_table(TableName=name)
    except ddb.exceptions.ResourceNotFoundException:
        ddb.create_table(TableName=name, BillingMode="PAY_PER_REQUEST",
                         AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}, {"AttributeName": "sk", "AttributeType": "S"}],
                         KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}])
        ddb.get_waiter("table_exists").wait(TableName=name)
        print(f"Created table {name}")


def seed(db):
    import service as S
    names = ["Alice", "Bob", "Carol", "Dave", "Erin"]
    users = []
    for n in names:
        email = f"{n.lower()}@demo.test"
        ref = db.get(f"EMAIL#{email}", "EMAIL")
        if ref:
            users.append(db.get(f"USER#{ref['userId']}", "PROFILE"))
        else:
            r = S.register(db, {"name": n, "email": email, "password": "Passw0rd1"})
            users.append(db.get(f"USER#{r['user']['id']}", "PROFILE"))
    ev = S.create_event(db, users[0], {"name": "Office Secret Santa", "description": "Team gift exchange. Keep it fun!",
                                       "budget": 25, "exchangeDate": str(date.today() + timedelta(days=14))})["event"]
    for u in users[1:]:
        S.join_event(db, u, {"code": ev["code"]})
    S.add_restriction(db, users[0], ev["id"], {"a": users[0]["id"], "b": users[1]["id"]})  # Alice & Bob can't match
    S.add_wish(db, users[1], ev["id"], {"title": "Cozy socks", "description": "Wool, size M", "url": ""})
    S.add_wish(db, users[2], ev["id"], {"title": "Pour-over coffee set", "description": "", "url": "https://example.com/coffee"})
    print(f"Seeded demo event '{ev['name']}' - invitation code {ev['code']}; log in as alice@demo.test / Passw0rd1")


if __name__ == "__main__":
    import local_server  # loads env
    from store import get_store
    if os.environ.get("STORE_BACKEND", "dynamodb") == "dynamodb":
        ensure_table()
    if "--seed" in sys.argv:
        seed(get_store())
