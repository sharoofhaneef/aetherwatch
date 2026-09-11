"""Versioned, local-only intelligence API. Existing research endpoints stay intact."""
from __future__ import annotations

import json
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, ConfigDict

from . import intelligence as intel
from .intel_patterns import patterns
from .replay import parse_instant
from .source_registry import coverage

Location=Annotated[str,Query(pattern='^[A-Z]{2}$')]


class WatchRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    story_id: str=Field(min_length=1,max_length=64)
    location: str=Field(default='GB',pattern='^[A-Z]{2}$')


class EditRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    operation: Literal['merge','split','undo']
    story_id: str | None=Field(default=None,max_length=64)
    target_id: str | None=Field(default=None,max_length=64)
    evidence_ids: list[str]=Field(default_factory=list,max_length=500)
    edit_id: str | None=Field(default=None,max_length=64)


def cutoff(at):
    if at is None:
        return None
    try:
        return parse_instant(at)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc


def local_write(request):
    origin=request.headers.get('origin')
    if request.url.hostname not in ('localhost','127.0.0.1','::1','testserver'):
        raise HTTPException(403,'Intelligence changes are available on the local application only')
    if origin and urlsplit(origin).netloc!=request.url.netloc:
        raise HTTPException(403,'Cross-origin changes are not allowed')


def router(get_store):
    api=APIRouter(prefix='/api/intel/v1')

    @api.get('/briefing')
    def briefing(location: Location='GB', county: Annotated[str,Query(max_length=100)]='',at: str | None=None):
        return intel.briefing(get_store(),location,county,cutoff(at))

    @api.get('/stories')
    def stories(at: str | None=None,limit: Annotated[int,Query(ge=1,le=100)]=50,offset: Annotated[int,Query(ge=0)]=0):
        items=intel.stories(get_store(),cutoff(at),limit+1,offset)
        return dict(api_version=1,known_at=cutoff(at),items=items[:limit],offset=offset,
                    next_offset=offset+limit if len(items)>limit else None)

    @api.get('/stories/{story_id}')
    def detail(story_id: str,location: Location='GB',at: str | None=None):
        when=cutoff(at)
        rows=intel.evidence(get_store(),story_id,when)
        if not rows:
            raise HTTPException(404,'No evidence for this story at the selected knowledge cutoff')
        with get_store()._conn() as c:
            history=intel._rows(c,'SELECT * FROM intel_assessments WHERE story_id=? AND location=? AND created<=? ORDER BY created DESC LIMIT 100',
                               (story_id,location,when if when is not None else intel.time.time()))
            edit_cutoff=when if when is not None else intel.time.time()
            edits=intel._rows(c,'SELECT id,created,operation,CASE WHEN undone<=? THEN undone ELSE NULL END AS undone FROM intel_edits WHERE created<=? ORDER BY created DESC LIMIT 50',
                             (edit_cutoff,edit_cutoff))
        for item in history:
            item['document']=json.loads(item['document'])
        return dict(api_version=1,id=story_id,known_at=when,evidence=rows,
                    assessments=intel.assess(get_store(),story_id,location,when),
                    assessment_history=history,edits=edits,
                    caveat='Source statements may conflict. Timeline ordering records arrival, not proof of causation.')

    @api.get('/sources')
    def sources(at: str | None=None):
        return dict(api_version=1,items=coverage(get_store(),cutoff(at)))

    @api.get('/patterns')
    def pattern_list(at: str | None=None):
        return patterns(get_store(),cutoff(at))

    @api.get('/watches')
    def watches():
        return intel.watches(get_store())

    @api.post('/watches')
    def watch(body: WatchRequest,request: Request):
        local_write(request)
        try:
            return intel.save_watch(get_store(),body.story_id,body.location)
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc

    @api.delete('/watches/{watch_id}')
    def disable(watch_id: str,request: Request):
        local_write(request)
        with get_store()._conn() as c:
            if not c.execute('UPDATE intel_watches SET enabled=0 WHERE id=?',(watch_id,)).rowcount:
                raise HTTPException(404,'Watch not found')
        return dict(status='disabled')

    @api.post('/edits')
    def edit(body: EditRequest,request: Request):
        local_write(request)
        try:
            result=intel.edit_membership(get_store(),**body.model_dump())
            intel.publish(get_store())
            return result
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc

    @api.post('/refresh')
    def refresh(request: Request):
        local_write(request)
        indexed=intel.bootstrap(get_store())
        intel.publish(get_store())
        return dict(indexed=indexed,status='updated',collection_started=False)

    return api
