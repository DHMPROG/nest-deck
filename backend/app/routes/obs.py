"""OBS: discovery for the Editor, live state, mixer, and scene import."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from sse_starlette.sse import EventSourceResponse

from ..database import engine
from ..events import broadcast
from ..models import Profile
from ..services import obs, obs_import
from ..services.obs_link import ObsError, ObsOffline, link

router = APIRouter(tags=["obs"])

# The eye cannot use OBS's 20 updates a second, and the Hub should not have to.
_METER_INTERVAL_S = 0.1
_KEEPALIVE_S = 15


class InputPatch(BaseModel):
    # In the body rather than the path: OBS names contain slashes ("Mic/Aux").
    name: str
    muted: Optional[bool] = None
    db: Optional[float] = Field(default=None, ge=-100, le=26)
    output: Optional[Literal["stream", "both", "headphones"]] = None


class PanicBody(BaseModel):
    on: bool


class ImportBody(BaseModel):
    # Omitted: the profile currently shown on the Deck.
    profile_id: Optional[str] = None


def _http(exc: ObsError) -> HTTPException:
    return HTTPException(503 if isinstance(exc, ObsOffline) else 409, str(exc))


@router.get("/obs/state")
async def obs_state() -> dict[str, Any]:
    """Never fails: an unreachable OBS comes back as ``connected: false``."""
    return await obs.snapshot()


@router.get("/obs/live")
async def obs_live() -> dict[str, Any]:
    """What the Deck mirrors. Later changes arrive as ``obs_state`` events."""
    return link.snapshot()


@router.patch("/obs/input")
async def patch_input(body: InputPatch) -> dict[str, Any]:
    try:
        await link.set_input(body.name, body.muted, body.db, body.output)
    except ObsError as exc:
        raise _http(exc) from exc
    return {"status": "ok"}


@router.post("/obs/panic")
async def obs_panic(body: PanicBody) -> dict[str, Any]:
    """Mute everything the audience hears, or restore it."""
    try:
        return await link.panic(body.on)
    except ObsError as exc:
        raise _http(exc) from exc


@router.get("/obs/meters")
async def stream_meters(request: Request):
    """Audio levels at 10 Hz, on their own stream so that only screens drawing
    them pay for it: ``{input: [left dB, right dB, pre-fader dB]}``."""

    async def generator():
        seen, last_sent = -1, time.monotonic()
        link.watch_meters()
        try:
            while not await request.is_disconnected():
                if link.meters_seq != seen:
                    seen, last_sent = link.meters_seq, time.monotonic()
                    yield {"event": "meters", "data": json.dumps(link.meters)}
                elif time.monotonic() - last_sent > _KEEPALIVE_S:
                    last_sent = time.monotonic()
                    yield {"event": "ping", "data": "{}"}
                await asyncio.sleep(_METER_INTERVAL_S)
        finally:
            link.unwatch_meters()

    return EventSourceResponse(generator())


@router.post("/obs/import-scenes")
async def import_scenes(body: ImportBody) -> dict[str, Any]:
    """One tile per OBS scene, on a page of their own. Safe to run again."""
    try:
        state = await link.ensure()
    except ObsError as exc:
        raise _http(exc) from exc

    def work() -> dict[str, Any]:
        with Session(engine) as session:
            profile = (
                session.get(Profile, body.profile_id)
                if body.profile_id
                else session.exec(select(Profile).where(Profile.active == True)).first()  # noqa: E712
            )
            if profile is None:
                raise HTTPException(404, "profile not found")
            return obs_import.import_scenes(session, profile.id, state["scenes"])

    result = await asyncio.to_thread(work)
    for page_id in result.pop("touched") + result["new_pages"]:
        broadcast("page_updated", page_id=page_id)
    return result
