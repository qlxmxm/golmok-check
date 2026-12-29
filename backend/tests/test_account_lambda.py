"""infra/account.yaml 에 들어 있는 Lambda 코드를 가짜 테이블로 확인한다."""
import json
import textwrap
from pathlib import Path

TEMPLATE = (Path(__file__).resolve().parents[2] / "infra" / "account.yaml").read_text(encoding="utf-8")


class Table:
    def __init__(self):
        self.rows = {}

    def put_item(self, Item):
        self.rows[Item["user"], Item["sort"]] = Item

    def delete_item(self, Key):
        self.rows.pop((Key["user"], Key["sort"]), None)

    def query(self, ExpressionAttributeValues, ExclusiveStartKey=0, **_):
        user = ExpressionAttributeValues[":u"]
        mine = [v for (u, _s), v in sorted(self.rows.items()) if u == user]
        page = {"Items": mine[ExclusiveStartKey:ExclusiveStartKey + 20]}  # 실제처럼 나눠서 준다
        if ExclusiveStartKey + 20 < len(mine):
            page["LastEvaluatedKey"] = ExclusiveStartKey + 20
        return page


def load():
    code = TEMPLATE.split("ZipFile: |\n", 1)[1].split("\n  Api:", 1)[0]
    space = {}
    exec(textwrap.dedent(code), space)
    space["table"] = Table()
    return space


def call(space, route, user="a", body=None, path=None):
    event = {"routeKey": route, "body": json.dumps(body) if body is not None else None, "pathParameters": path,
             "requestContext": {"authorizer": {"jwt": {"claims": {"sub": user}}}}}
    res = space["handler"](event, None)
    return res["statusCode"], json.loads(res["body"])


ITEM = {"kind": "fav", "id": "abc", "industry": "커피-음료", "place": {"lat": 37.57, "lon": 126.98}, "grade": "보통"}


def test_users_see_only_their_own_items():
    space = load()
    assert call(space, "PUT /account/items", body={**ITEM, "user": "b"})[0] == 200
    assert len(call(space, "GET /account/items")[1]["items"]) == 1
    assert call(space, "GET /account/items", user="b")[1]["items"] == []
    call(space, "DELETE /account/items/{kind}/{id}", user="b", path={"kind": "fav", "id": "abc"})
    assert len(call(space, "GET /account/items")[1]["items"]) == 1
    call(space, "DELETE /account/items/{kind}/{id}", path={"kind": "fav", "id": "abc"})
    assert call(space, "GET /account/items")[1]["items"] == []


def test_bad_input_is_rejected():
    space = load()
    for change in ({"kind": "x"}, {"id": "a#b"}, {"place": {"lat": 0, "lon": 0}}, {"place": None}, {"memo": "x" * 501}):
        assert call(space, "PUT /account/items", body={**ITEM, **change})[0] == 400, change
    assert space["table"].rows == {}


def test_history_returns_the_newest_50():
    space = load()
    for n in range(60):
        space["table"].put_item({**ITEM, "kind": "his", "id": f"{(n * 37) % 60:02}", "at": n,
                                 "user": "a", "sort": f"his#{(n * 37) % 60:02}"})
    items = call(space, "GET /account/items")[1]["items"]
    assert [i["at"] for i in items] == list(range(59, 9, -1))
