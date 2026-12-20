"""Offline stand-in for boto3 + botocore, used ONLY by test_dynamo_store.py when no DynamoDB
(LocalStack/AWS) is reachable. It mimics the DynamoDB behaviours DynamoStore depends on:
  * numbers come back as Decimal, floats are rejected on write (like boto3's TypeSerializer)
  * ConditionExpression attribute_not_exists -> ClientError(ConditionalCheckFailedException)
  * Query is paginated (LastEvaluatedKey) and results are sorted by sort key
It is NOT a substitute for the real LocalStack run (see README)."""
import copy, sys, types
from decimal import Decimal

TABLES = {}          # table name -> {(pk, sk): item}; module-level so a new "process" sees old data
PAGE_SIZE = 2        # tiny page so pagination code is really exercised


class ClientError(Exception):
    def __init__(self, response, operation_name):
        super().__init__(f"{operation_name}: {response}")
        self.response = response


def _to_stored(o):
    if isinstance(o, bool) or o is None or isinstance(o, str):
        return o
    if isinstance(o, float):
        raise TypeError("Float types are not supported. Use Decimal types instead.")
    if isinstance(o, int):
        return Decimal(o)
    if isinstance(o, dict):
        return {k: _to_stored(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_to_stored(v) for v in o]
    return o


class _Cond:
    def __init__(self, fn):
        self.fn = fn

    def __and__(self, other):
        return _Cond(lambda pk, sk: self.fn(pk, sk) and other.fn(pk, sk))


class Key:
    def __init__(self, name):
        self.name = name

    def eq(self, v):
        return _Cond(lambda pk, sk: (pk if self.name == "pk" else sk) == v)

    def begins_with(self, v):
        return _Cond(lambda pk, sk: (pk if self.name == "pk" else sk).startswith(v))


class Table:
    def __init__(self, name):
        self.rows = TABLES.setdefault(name, {})

    def put_item(self, Item, ConditionExpression=None):
        key = (Item["pk"], Item["sk"])
        if ConditionExpression and key in self.rows:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException", "Message": "The conditional request failed"}}, "PutItem")
        self.rows[key] = _to_stored(copy.deepcopy(Item))
        return {}

    def get_item(self, Key):
        item = self.rows.get((Key["pk"], Key["sk"]))
        return {"Item": copy.deepcopy(item)} if item else {}

    def delete_item(self, Key):
        self.rows.pop((Key["pk"], Key["sk"]), None)
        return {}

    def scan(self):
        return {"Items": [copy.deepcopy(v) for _, v in sorted(self.rows.items())]}

    def query(self, KeyConditionExpression, ExclusiveStartKey=None):
        keys = sorted(k for k in self.rows if KeyConditionExpression.fn(*k))
        if ExclusiveStartKey:
            keys = [k for k in keys if k > (ExclusiveStartKey["pk"], ExclusiveStartKey["sk"])]
        page = keys[:PAGE_SIZE]
        out = {"Items": [copy.deepcopy(self.rows[k]) for k in page]}
        if len(keys) > PAGE_SIZE:
            out["LastEvaluatedKey"] = {"pk": page[-1][0], "sk": page[-1][1]}
        return out


def install():
    """Register fake boto3/botocore modules so `import boto3` inside store.py resolves to them."""
    boto3 = types.ModuleType("boto3")
    boto3.resource = lambda service, **kw: types.SimpleNamespace(Table=Table)
    dyn = types.ModuleType("boto3.dynamodb")
    cond = types.ModuleType("boto3.dynamodb.conditions")
    cond.Key = Key
    boto3.dynamodb = dyn
    dyn.conditions = cond
    botocore = types.ModuleType("botocore")
    exc = types.ModuleType("botocore.exceptions")
    exc.ClientError = ClientError
    botocore.exceptions = exc
    sys.modules.update({"boto3": boto3, "boto3.dynamodb": dyn, "boto3.dynamodb.conditions": cond,
                        "botocore": botocore, "botocore.exceptions": exc})
