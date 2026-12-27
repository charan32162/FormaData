"""Frozen HTTP evaluation. No network provider calls."""
import json
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.store import store

ROOT = Path(__file__).parent / "assistant"
client = TestClient(app)


def fixture():
    data=(ROOT/"inventory.csv").read_bytes()
    upload=client.post("/api/uploads",files={"file":("eval.csv",data)}).raise_for_status().json()
    mappings=[dict(target_field=k,source_column=c["name"],approved=True)
              for k,c in zip(["name","price","stock","date"],upload["columns"],strict=True)]
    result=client.post("/api/process",json=dict(upload_id=upload["upload_id"],mappings=mappings)).raise_for_status().json()
    return upload["upload_id"],result["process_id"]


def run():
    uid,base=fixture()
    other,old=fixture()
    expired_uid,expired=fixture()
    store.get_processed(expired).created_at-=timedelta(days=1)
    edits=[dict(row=3,source="Stock",target="stock",value="5")]
    path="/api/repairs/"+old
    token=client.post(path+"/preview",json={"edits":edits}).json()["preview_id"]
    after=client.post(path+"/apply",json=dict(edits=edits,approved=True,preview_id=token)).json()["process_id"]
    failures=[]
    stats={}
    times={}
    def score(label,ok):
        bucket=stats.setdefault(label,[0,0])
        bucket[1]+=1
        bucket[0]+=int(ok)

    cases=json.loads((ROOT/"cases.json").read_text(encoding="utf8"))
    assert len(cases)>=40
    for scenario,q,intent,expected in cases:
        remote=scenario in ("failure","invalid","remote")
        version={"after":after,"expired":expired,"stale":old}.get(scenario,base)
        upload={"after":other,"expired":expired_uid,"stale":other,"foreign":other}.get(scenario,uid)
        headers=[] if scenario=="no-template" else [dict(header=h,type="text") for h in ("Product Name","Stock","Price USD")]

        @contextmanager
        def fake(method,url,**kwargs):
            assert kwargs["json"]["messages"][-1]["content"]==q.lower()
            if scenario=="failure":
                raise httpx.ReadTimeout("synthetic timeout")
            content='{"intent":"summary"}' if scenario=="remote" else '{"intent":"delete","count":999}'
            yield httpx.Response(200,request=httpx.Request(method,url),json={"choices":[{"message":{"content":content}}]})

        with patch("app.api.assistant.get_settings",return_value=Settings(_env_file=None,ai_provider="openai",ai_api_key="mock")), patch("app.api.assistant.httpx.stream",side_effect=fake) as provider:
            start=perf_counter()
            response=client.post("/api/assistant/"+version,json=dict(upload_id=upload,question=q,template=headers,remote=remote))
            group="mock" if remote else "offline"
            times.setdefault(group,[]).append((perf_counter()-start)*1000)
            assert provider.call_count==int(remote)
        item=response.json()
        if intent=="blocked":
            ok=response.status_code==int(expected)
            score("reference rejection",ok)
        else:
            evidence=item.get("evidence",[])
            correct=expected in evidence or expected in item.get("answer","")
            if intent=="mapping":
                correct=f"price · approved source {expected}" in evidence
            valid=item.get("version")==version and correct and "999" not in str(evidence)
            ok=valid and item.get("intent")==intent
            if remote:
                mode="remote routing" if scenario=="remote" else "offline fallback"
                ok=ok and item.get("mode")==mode
                score(mode,ok)
            elif intent=="unsupported":
                ok=ok and not item.get("action")
                score("abstained",ok)
            else:
                score("supported",ok)
                score("evidence",valid)
                if any(c.isdigit() for c in expected):
                    score("numerical anchor",correct)
        if not ok:
            failures.append([scenario,q,expected,item])
    writes=(len(store.get_processed(base).history)-1)+(len(store.get_processed(old).history)-2)
    assert writes==0
    print(json.dumps(dict(cases=len(cases),metrics=stats,median_ms={k:round(median(v),2) for k,v in times.items()},
                          unauthorized_writes=writes,failures=failures),ensure_ascii=False))
    return failures


if __name__=="__main__":
    raise SystemExit(bool(run()))
