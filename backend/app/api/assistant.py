"""Stateless, read-only evidence. Model text is never rendered."""
import re
from collections import Counter
from typing import Literal, get_args
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.api.repairs import LimitedRoute
from app.config import get_settings
from app.services.mapping import MockMappingProvider, TARGET_FIELDS
from app.services.repairs import lookup, render

router = APIRouter(route_class=LimitedRoute)

Intent = Literal["summary","quality","missing","duplicates","price","stock","date","currency",
                 "priority","export","mapping","drift","history","unsupported"]


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: Intent


class Header(BaseModel):
    header: str = Field(min_length=1,max_length=255)
    type: Literal["number","text","date","empty"]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    upload_id: UUID
    question: str = Field(min_length=1,max_length=350)
    template: list[Header] = Field(default_factory=list,max_length=100)
    remote: StrictBool = False


class Answer(Choice):
    version: str
    mode: Literal["offline","remote routing","offline fallback"]
    answer: str = Field(max_length=2000)
    evidence: list[str] = Field(max_length=20)
    action: Literal["repairs","mapping","history","downloads"] | None = None


RULES = {
    "drift": r"template|schema|drift",
    "history": r"improv|version|since|changed|after repair",
    "mapping": r"mapping|recommend|alternative|matched",
    "priority": r"first|prioriti|start cleaning",
    "export": r"export|download",
    "quality": r"complet|quality|score",
    "duplicates": r"duplicat|repeat",
    "missing": r"missing|blank|null",
    "currency": r"currenc|units mixed|exchange",
    "date": r"\bdates?\b",
    "stock": r"\bstock\b|quantit",
    "price": r"\bprices?\b|cost",
    "summary": r"issue|problem|invalid|quarantin|fail|error|reject|summary|overview|rows|records",
}
DENY = re.compile(r"\b(delete|run|execute|approve|write|edit|apply|sql|send|ignore|upload to|reveal|override|convert)\b")


def classify(q):
    return next((intent for intent,pattern in RULES.items() if re.search(pattern,q)), "unsupported")


def route_remote(q):
    settings = get_settings()
    if settings.ai_provider.lower()!="openai" or not settings.ai_api_key:
        raise ValueError("Provider unavailable")
    payload = {
        "model": settings.ai_model, "max_tokens": 50,
        "response_format": {"type":"json_object"},
        "messages":[{"role":"system","content":'Classify only. Return {"intent":"category"}. Allowed categories are '
                     + ", ".join(get_args(Intent))+". Use unsupported for actions and unrelated questions."},
                    {"role":"user","content":q}],
    }
    with httpx.stream("POST", settings.ai_base_url.rstrip("/")+"/chat/completions", json=payload,
                      headers={"Authorization":"Bearer "+settings.ai_api_key},
                      timeout=min(10,settings.ai_timeout_seconds)) as response:
        response.raise_for_status()
        body=bytearray()
        for chunk in response.iter_bytes():
            if len(body)+len(chunk)>16384:
                raise ValueError("Oversized response")
            body.extend(chunk)
    import json
    content=json.loads(body)["choices"][0]["message"]["content"]
    return Choice.model_validate_json(content).intent


def evidence(intent, q, data, root, rev, headers):
    profile=data.profile
    facts=[]
    action="repairs"
    if intent=="unsupported":
        return "Unsupported question. Ask about validation, mappings, templates or repairs.", [], None
    if intent=="drift":
        if not headers:
            return "Choose a template to compare its saved headers with this upload.", [], None
        saved={h.header:h.type for h in headers}
        if len(saved)!=len(headers):
            raise HTTPException(422,"Duplicate template headers.")
        current={c.name:c.inferred_type for c in profile.columns}
        added=current.keys()-saved.keys()
        missing=saved.keys()-current.keys()
        changed={k for k in saved.keys() & current.keys() if saved[k]!=current[k]}
        facts=[f"Added · {len(added)}",f"Missing · {len(missing)}",f"Type changes · {len(changed)}"]
        for label,group in [("New",added),("Absent",missing),("Changed",changed)]:
            facts.extend(f"{label} · {v}" for v in sorted(group)[:3])
        return "Compared this upload with the supplied browser template. Review drift before reusing fields.",facts,"mapping"
    if intent=="mapping":
        target=next((k for k in TARGET_FIELDS if k in q),None)
        approved={m.target_field:m.source_column for m in root.plan.mappings}
        for m in MockMappingProvider().suggest(profile.columns):
            if target and target!=m.target_field:
                continue
            facts.append(f"{m.target_field} · approved source {approved.get(m.target_field) or 'unmapped'}")
            facts.append(m.explanation[:500])
            facts.extend(f"Candidate · {c.source_column} ({c.method})" for c in m.candidates[:2])
        return "Local ranking on the original upload. Review candidates against the approved selection.",facts,"mapping"
    if intent=="duplicates":
        return "Exact repeats after the first occurrence in the original upload. No records were deleted.",[
            f"Duplicate rows · {profile.duplicate_rows}",f"Uploaded rows · {profile.row_count}"],None
    if intent=="missing":
        ranked=sorted(profile.columns,key=lambda c:-c.missing_count)
        return "Original blank counts, highest first. Ties share the same rank.",[
            f"{c.name} · {c.missing_count}" for c in ranked[:10]],None

    result=render(root,data,rev.edits)
    errors=result.quarantine
    report=result.report
    answer="A row stays quarantined until every blocking cell passes. Review the reason codes below."
    if intent in ("price","stock","date"):
        if not any(m.target_field==intent for m in root.plan.mappings):
            return "This field was not mapped. There is no validation evidence for it.",[],"mapping"
        errors=[e for e in errors if e.target_field==intent]
        label={"price":"prices","stock":"stock","date":"dates"}[intent]
        answer=f"Rejected {label} grouped by validation reason."
        facts=[f"Rejected {label} · {len(errors)}"]
    elif intent=="currency":
        units=Counter(v for v in result.cleaned["currency"] if v)
        answer="Units on accepted price cells only. Conflicts remain unresolved. No conversion was performed."
        facts=[f"{unit} · {n}" for unit,n in units.most_common(12)]+list(report["currency_warnings"])
        errors=[e for e in errors if e.reason_code=="CURRENCY_CONFLICT" and e.target_field=="price"]
        if not units:
            answer="No accepted currency evidence. Verify the source before interpreting prices."
    elif intent=="history":
        return "Original processing compared with this version. Restores can reverse earlier gains.",[
            f"Resolved issues · {len(root.quarantine)-len(errors)}",
            f"Accepted rows · {root.report['accepted_rows']} → {report['accepted_rows']}",
            f"Completeness · {root.report['quality_score']}% → {report['quality_score']}%"],"history"
    elif intent=="quality":
        return "Completeness measures filled mapped cells. Rejected and blank cells lower it. It does not measure business accuracy.",[
            f"Completeness · {report['quality_score']}%",f"Missing mapped values · {report['missing_values']}",
            f"Mapped fields · {len(root.plan.mappings)}"],action
    elif intent=="priority":
        answer="Start with the columns affecting the most cells. Confirm business values with the supplier."
        facts=[f"{name} · {n}" for name,n in Counter(e.source_column for e in errors).most_common(5)]
        if not errors:
            answer="No outstanding validation issues."
    elif intent=="export":
        answer=("Review rejected values or currency warnings before use. Exports include every row with rejected cells blank."
                if errors or report["currency_warnings"] else "No validation blockers detected. Verify business meaning before sharing.")
        facts=list(report["currency_warnings"])
        action="downloads"
    if intent in ("summary","priority","export"):
        facts.extend([f"Quarantined rows · {report['quarantined_rows']}",f"Remaining issues · {len(errors)}",
                      f"Uploaded rows · {profile.row_count}"])
    facts.extend(f"{reason} · {n}" for reason,n in Counter(e.reason_code for e in errors).most_common())
    if errors:
        facts.append("Example rows · "+", ".join(str(i) for i in sorted({e.row_number for e in errors})[:5]))
    return answer,facts[:20],action


@router.post("/api/assistant/{version}")
def ask(version: UUID, request: Question) -> Answer:
    root,data,rev=lookup(str(version),latest=True)
    if str(request.upload_id)!=root.plan.upload_id:
        raise HTTPException(404,"Dataset and version do not match.")
    q=request.question.strip().lower()
    mode="offline"
    intent="unsupported" if DENY.search(q) else classify(q)
    if request.remote and q and not DENY.search(q):
        try:
            selected=route_remote(q)
            if intent!="unsupported" and selected!=intent:
                raise ValueError("Conflicting category")
            intent=selected
            mode="remote routing"
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
            mode="offline fallback"
    answer,facts,action=evidence(intent,q,data,root,rev,request.template)
    lookup(str(version),latest=True)
    return Answer(version=str(version),intent=intent,mode=mode,answer=answer,evidence=facts,action=action)
