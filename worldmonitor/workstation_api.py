"""Read-only consumer routes; explicit local analyst mutations are separate."""
from typing import Annotated, Any
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from . import workstation as ws
from .intel_api import cutoff, local_write


class RecordRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    kind: str=Field(max_length=30)
    document: dict[str,Any]
    case_id: str | None=Field(default=None,max_length=64)
    logical_id: str | None=Field(default=None,max_length=64)
    dependencies: list[str]=Field(default_factory=list,max_length=500)
    event_time: float | None=Field(default=None,allow_inf_nan=False)


def router(get_store):
    api=APIRouter(prefix='/api/workstation/v1')
    Limit=Annotated[int,Query(ge=1,le=100)]

    def call(fn,*args,**kwargs):
        try: return fn(get_store(),*args,**kwargs)
        except ValueError as exc: raise HTTPException(400,str(exc)) from exc

    @api.get('/search')
    def search(q: Annotated[str,Query(max_length=200)]='',category: str='',region: str='',country: str='',source: str='',at: str|None=None,limit: Limit=50,offset: Annotated[int,Query(ge=0,le=100000)]=0):
        return call(ws.search,dict(q=q,category=category,region=region,country=country,source=source),cutoff(at),limit,offset)

    @api.get('/cases/{case_id}')
    def case(case_id: str,at: str|None=None,offset: Annotated[int,Query(ge=0,le=100000)]=0,limit: Limit=50):
        return call(ws.case_file,case_id,cutoff(at),offset,limit)

    @api.get('/evidence/{evidence_id}')
    def evidence(evidence_id: str,at: str|None=None):
        return call(ws.evidence_detail,evidence_id,cutoff(at))

    @api.get('/graph/{case_id}')
    def graph(case_id: str,at: str|None=None,limit: Annotated[int,Query(ge=2,le=500)]=200):
        return call(ws.graph,case_id,cutoff(at),limit)

    @api.get('/graph')
    def overview(q: str='',category: str='',region: str='',at: str|None=None):
        return call(ws.graph_overview,dict(q=q,category=category,region=region),cutoff(at))

    @api.get('/records')
    def records(kind: str|None=None,case_id: str|None=None,at: str|None=None):
        return dict(items=call(ws.records,kind,case_id,cutoff(at)))

    @api.post('/records')
    def record(body: RecordRequest,request: Request):
        local_write(request)
        if body.kind not in {'claim','assessment','entity','relationship','followup','condition','family','watch','case_retention'}:
            raise HTTPException(400,'Record kind is reserved for the worker')
        return call(ws.append,**body.model_dump())

    @api.get('/briefing')
    def briefing(at: str|None=None,budget: Annotated[int,Query(ge=128,le=16000)]=1200):
        return call(ws.briefing,cutoff(at),budget)

    @api.get('/health')
    def health(at: str|None=None):
        return dict(worker=call(ws.worker_health,cutoff(at)),archive=call(ws.archive_status),cloud_models_enabled=False)

    @api.get('/sources')
    def sources(at: str|None=None):
        from .official_sources import directory
        return dict(items=directory(get_store(),cutoff(at)))

    @api.get('/analytics/{kind}')
    def analytics(kind: str,at: str|None=None,region: str=''):
        from .workstation_analytics import analyze
        return call(analyze,kind,cutoff(at),region)

    @api.post('/refresh')
    def refresh(request: Request):
        local_write(request)
        ws.maintenance(get_store())
        return dict(status='complete',collection_started=False)

    return api
