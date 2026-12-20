"""Single-table storage. DynamoStore talks to DynamoDB (LocalStack or real AWS);
FileStore is a JSON-file fallback with the same interface for running without Docker/AWS."""
import json, os, threading

TABLE_DEFAULT = "SecretSantaTable"


class FileStore:
    def __init__(self, path=None):
        self.path = path or os.environ.get("LOCAL_DB_FILE", ".local/db.json")
        self.lock = threading.RLock()
        self.data = {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)

    def _flush(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)

    def put(self, item, if_absent=False):
        with self.lock:
            part = self.data.setdefault(item["pk"], {})
            if if_absent and item["sk"] in part:
                return False
            part[item["sk"]] = json.loads(json.dumps(item))
            self._flush()
            return True

    def get(self, pk, sk):
        with self.lock:
            item = self.data.get(pk, {}).get(sk)
            return json.loads(json.dumps(item)) if item else None

    def query(self, pk, prefix=""):
        with self.lock:
            part = self.data.get(pk, {})
            return [json.loads(json.dumps(part[k])) for k in sorted(part) if k.startswith(prefix)]

    def delete(self, pk, sk):
        with self.lock:
            if self.data.get(pk, {}).pop(sk, None) is not None:
                if not self.data[pk]:
                    del self.data[pk]
                self._flush()


class DynamoStore:
    def __init__(self, table=None, endpoint=None, region=None):
        import boto3  # imported lazily so the file fallback needs no dependencies
        kwargs = {}
        endpoint = endpoint or os.environ.get("DYNAMODB_ENDPOINT")
        if endpoint:
            kwargs["endpoint_url"] = endpoint
        res = boto3.resource("dynamodb", region_name=region or os.environ.get("AWS_REGION", "us-east-1"), **kwargs)
        self.table_name = table or os.environ.get("TABLE_NAME", TABLE_DEFAULT)
        self.table = res.Table(self.table_name)

    def put(self, item, if_absent=False):
        from botocore.exceptions import ClientError
        try:
            if if_absent:
                self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk) AND attribute_not_exists(sk)")
            else:
                self.table.put_item(Item=item)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def get(self, pk, sk):
        return self.table.get_item(Key={"pk": pk, "sk": sk}).get("Item")

    def query(self, pk, prefix=""):
        from boto3.dynamodb.conditions import Key
        cond = Key("pk").eq(pk) & Key("sk").begins_with(prefix) if prefix else Key("pk").eq(pk)
        items, kwargs = [], {"KeyConditionExpression": cond}
        while True:
            r = self.table.query(**kwargs)
            items += r.get("Items", [])
            if "LastEvaluatedKey" not in r:
                return items
            kwargs["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def delete(self, pk, sk):
        self.table.delete_item(Key={"pk": pk, "sk": sk})


_store = None


def get_store():
    global _store
    if _store is None:
        backend = os.environ.get("STORE_BACKEND", "dynamodb").lower()
        _store = FileStore() if backend == "file" else DynamoStore()
    return _store


def set_store(store):
    global _store
    _store = store
