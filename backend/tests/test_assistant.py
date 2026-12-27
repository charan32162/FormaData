from fastapi.testclient import TestClient

from app.main import app
from app.store import store

client=TestClient(app)


def session():
    p=client.post("/api/uploads",files={"file":("items.csv",b"Product,Hidden\nDesk,private-string\n")}).json()
    plan=dict(upload_id=p["upload_id"],mappings=[dict(target_field="name",source_column="Product",approved=True)])
    pid=client.post("/api/process",json=plan).json()["process_id"]
    return "/api/assistant/"+pid,dict(upload_id=p["upload_id"])


def test_no_unmapped_price_claim_or_private_value():
    path,base=session()
    result=client.post(path,json=dict(base,question="How many invalid prices?"))
    assert "not mapped" in result.json()["answer"] and not result.json()["evidence"]
    assert "private-string" not in client.post(path,json=dict(base,question="Missing values?")).text


def test_strict_consent_limits_and_no_action(monkeypatch):
    path,base=session()
    monkeypatch.setattr("app.api.assistant.route_remote",lambda _: (_ for _ in ()).throw(AssertionError()))
    for extra in [dict(remote=1),dict(question="a"*351),dict(command="run"),dict(template=[{}])]:
        assert client.post(path,json={**base,"question":"Summary",**extra}).status_code==422
    for q in ["Show issues","Apply repairs","Delete saved templates"]:
        result=client.post(path,json=dict(base,question=q)).json()
        assert result["mode"]=="offline"
    assert len(store.get_processed(path.split("/")[-1]).history)==1
