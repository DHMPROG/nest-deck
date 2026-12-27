"""Long-lived link to OBS: live state, audio meters and mixer control.

``services.obs`` opens one connection per button press, which is fine for a tap
but cannot tell the Deck what OBS is doing. This module keeps a single
obs-websocket v5 connection open, mirrors what the Deck shows (scene, live,
recording, audio inputs) and pushes every change as an ``obs_state`` SSE event.

It only connects while someone is watching (a Deck or an Editor on the event
stream) and lets go after a minute without anyone, so an OBS left open is not
held by an idle server. Everything here runs on the main event loop.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import itertools
import json
import math
import time
from typing import Any, Awaitable, Callable, Optional

from ..events import broadcast, broadcaster
from . import obs as obs_config

RETRY_S = 5.0
# A refused password will not fix itself: no need to fill OBS's log with it.
AUTH_RETRY_S = 30.0
IDLE_S = 60.0
POLL_S = 2.0
REQUEST_TIMEOUT_S = 4.0

# obs-websocket event subscription bits.
_GENERAL, _CONFIG, _SCENES, _INPUTS, _OUTPUTS = 1, 2, 4, 8, 64
_VOLUME_METERS = 1 << 16
_BASE_EVENTS = _GENERAL | _CONFIG | _SCENES | _INPUTS | _OUTPUTS

_CLOSE_AUTH_FAILED = 4009

METER_FLOOR_DB = -60.0

# OBS's own names for where an input goes, against the two buttons of a strip.
MONITOR = {
    "stream": "OBS_MONITORING_TYPE_NONE",
    "both": "OBS_MONITORING_TYPE_MONITOR_AND_OUTPUT",
    "headphones": "OBS_MONITORING_TYPE_MONITOR_ONLY",
}
_MONITOR_NAMES = {value: key for key, value in MONITOR.items()}


class ObsError(Exception):
    """Anything that stopped a request, with a message fit for the user."""


class ObsOffline(ObsError):
    pass


def _auth(password: str, challenge: dict[str, str]) -> str:
    """The obs-websocket v5 handshake: two rounds of salted SHA-256."""

    def digest(text: str) -> str:
        return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()

    return digest(digest(password + challenge["salt"]) + challenge["challenge"])


def _to_db(mul: float) -> float:
    if not mul or mul <= 0:
        return METER_FLOOR_DB
    return round(max(METER_FLOOR_DB, 20 * math.log10(mul)), 1)


def _is_mic(kind: str) -> bool:
    return "input_capture" in kind


class _Clock:
    """Elapsed time of an output, extrapolated between two OBS answers."""

    def __init__(self) -> None:
        self._ms = 0.0
        self._since: Optional[float] = None

    def set(self, ms: float, running: bool) -> None:
        self._ms = ms
        self._since = time.monotonic() if running else None

    @property
    def ms(self) -> int:
        extra = (time.monotonic() - self._since) * 1000 if self._since is not None else 0
        return int(self._ms + extra)


class ObsLink:
    def __init__(self) -> None:
        self._ws: Any = None
        self._task: Optional[asyncio.Task] = None
        self._jobs: set[asyncio.Task] = set()
        self._pending: dict[str, asyncio.Future] = {}
        self._ids = itertools.count(1)
        self._wake: Optional[asyncio.Event] = None
        self._ready: Optional[asyncio.Event] = None
        self._hold_until = 0.0
        self._publish_handle: Optional[asyncio.TimerHandle] = None

        self._meter_listeners = 0
        self.meters: dict[str, list[float]] = {}
        self.meters_seq = 0

        # Inputs silenced by the panic button, to give back on the second press.
        # Kept across a reconnect, or they would stay muted for good.
        self._panic: Optional[list[str]] = None

        self._address = ""
        self._error: Optional[str] = None
        self._reset()

    def _reset(self) -> None:
        self._connected = False
        self._version: Optional[str] = None
        self._scene: Optional[str] = None
        self._scenes: list[str] = []
        self._stream = {"active": False, "reconnecting": False}
        self._stream_clock = _Clock()
        self._health: Optional[dict[str, float]] = None
        self._last_bytes: Optional[tuple[float, int]] = None
        self._record = {"active": False, "paused": False}
        self._record_clock = _Clock()
        self._replay: Optional[bool] = None
        self._vcam: Optional[bool] = None
        self._inputs: dict[str, dict[str, Any]] = {}
        self.meters = {}
        self.meters_seq += 1

    # -- lifecycle -----------------------------------------------------------

    def start(self) -> None:
        self._wake = asyncio.Event()
        self._ready = asyncio.Event()
        self._task = asyncio.create_task(self._supervise())

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        self._task = None

    def reconnect(self) -> None:
        """The address or password changed: drop the socket and try again now."""
        self._hold()
        if self._ws is not None:
            self._spawn(self._ws.close())
        if self._wake is not None:
            self._wake.set()

    def _hold(self, seconds: float = 15.0) -> None:
        self._hold_until = max(self._hold_until, time.monotonic() + seconds)

    def _wanted(self) -> bool:
        return (
            broadcaster.subscriber_count > 0
            or self._meter_listeners > 0
            or time.monotonic() < self._hold_until
        )

    async def _sleep(self, seconds: float) -> None:
        """Wait, unless something asks for the link meanwhile."""
        assert self._wake is not None
        try:
            await asyncio.wait_for(self._wake.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass
        self._wake.clear()

    async def _supervise(self) -> None:
        while True:
            if not self._wanted():
                await self._sleep(1.0)
                continue

            delay = RETRY_S
            try:
                await self._session()
                error = "connexion à OBS perdue"
            except asyncio.CancelledError:
                self._teardown()
                raise
            except _AuthRefused as exc:
                error, delay = str(exc), AUTH_RETRY_S
            except Exception as exc:  # noqa: BLE001 - OBS closed is the normal case
                error = _reason(exc)

            self._teardown()
            changed = self._connected or error != self._error
            self._reset()
            self._error = error
            if changed:
                self._publish()
            assert self._ready is not None
            self._ready.set()  # let anyone waiting see the failure
            await self._sleep(delay)

    def _teardown(self) -> None:
        self._ws = None
        for job in list(self._jobs):
            job.cancel()
        for future in self._pending.values():
            if not future.done():
                future.set_exception(ObsOffline("connexion à OBS perdue"))
        self._pending.clear()

    def _spawn(self, work: Awaitable[Any]) -> None:
        """Run follow-up requests off the receive loop, which must keep reading."""

        async def guarded() -> None:
            try:
                await work
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - the next event or poll catches up
                pass

        job = asyncio.create_task(guarded())
        self._jobs.add(job)
        job.add_done_callback(self._jobs.discard)

    # -- one connection ------------------------------------------------------

    async def _session(self) -> None:
        from websockets.asyncio.client import connect
        from websockets.exceptions import ConnectionClosed

        host, port, password = obs_config._connection()
        self._address = f"{host}:{port}"
        assert self._ready is not None
        self._ready.clear()

        async with connect(
            f"ws://{host}:{port}",
            subprotocols=["obswebsocket.json"],  # type: ignore[list-item]
            open_timeout=3,
            close_timeout=1,
            max_size=None,
            # OBS is on this machine or the LAN, never behind the system proxy.
            proxy=None,
        ) as ws:
            hello = json.loads(await asyncio.wait_for(ws.recv(), 3))["d"]
            identify: dict[str, Any] = {
                "rpcVersion": 1,
                "eventSubscriptions": self._subscriptions(),
            }
            if "authentication" in hello:
                if not password:
                    raise _AuthRefused("OBS demande un mot de passe WebSocket")
                identify["authentication"] = _auth(password, hello["authentication"])
            await ws.send(json.dumps({"op": 1, "d": identify}))

            try:
                await asyncio.wait_for(ws.recv(), 3)
            except ConnectionClosed as exc:
                if exc.rcvd is not None and exc.rcvd.code == _CLOSE_AUTH_FAILED:
                    raise _AuthRefused("mot de passe WebSocket refusé") from exc
                raise

            self._ws = ws
            self._spawn(self._first_sync(ws))
            self._spawn(self._poll())
            try:
                async for raw in ws:
                    self._receive(json.loads(raw))
            except ConnectionClosed:
                pass

    def _receive(self, message: dict[str, Any]) -> None:
        op, data = message.get("op"), message.get("d", {})
        if op == 7:  # response
            future = self._pending.pop(data.get("requestId", ""), None)
            if future is not None and not future.done():
                future.set_result(data)
        elif op == 5:  # event
            self._on_event(data.get("eventType", ""), data.get("eventData") or {})

    async def request(self, kind: str, data: Optional[dict] = None) -> dict[str, Any]:
        if self._ws is None:
            raise ObsOffline(self._error or "OBS n’est pas connecté")
        request_id = str(next(self._ids))
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        payload = {"requestType": kind, "requestId": request_id}
        if data:
            payload["requestData"] = data
        try:
            await self._ws.send(json.dumps({"op": 6, "d": payload}))
            answer = await asyncio.wait_for(future, REQUEST_TIMEOUT_S)
        except asyncio.TimeoutError as exc:
            raise ObsError("OBS ne répond pas") from exc
        except ObsError:
            raise
        except Exception as exc:  # noqa: BLE001 - socket closed under us
            raise ObsOffline("connexion à OBS perdue") from exc
        finally:
            self._pending.pop(request_id, None)

        status = answer.get("requestStatus", {})
        if not status.get("result"):
            raise ObsError(status.get("comment") or f"{kind} refusé par OBS")
        return answer.get("responseData") or {}

    async def _optional(self, kind: str, data: Optional[dict] = None) -> Optional[dict]:
        """A request OBS may legitimately refuse (no replay buffer, no audio…)."""
        try:
            return await self.request(kind, data)
        except ObsOffline:
            raise
        except ObsError:
            return None

    # -- mirroring OBS -------------------------------------------------------

    async def _first_sync(self, ws: Any) -> None:
        try:
            await self._sync_all()
        except ObsError:
            # OBS accepts the socket before it has finished loading, then refuses
            # every request. Hang up; the supervisor comes back in a moment.
            await ws.close()
            return
        self._connected = True
        self._error = None
        assert self._ready is not None
        self._ready.set()
        self._publish()

    async def _sync_all(self) -> None:
        version = await self.request("GetVersion")
        self._version = version.get("obsVersion")
        await asyncio.gather(
            self._sync_scenes(),
            self._sync_stream(),
            self._sync_record(),
            self._sync_inputs(),
        )
        replay, vcam = await asyncio.gather(
            self._optional("GetReplayBufferStatus"), self._optional("GetVirtualCamStatus")
        )
        self._replay = replay.get("outputActive") if replay else None
        self._vcam = vcam.get("outputActive") if vcam else None
        self._publish()

    async def _sync_scenes(self) -> None:
        answer = await self.request("GetSceneList")
        self._scene = answer.get("currentProgramSceneName")
        # OBS lists scenes bottom-up; show them in the order of its own dock.
        self._scenes = [s["sceneName"] for s in reversed(answer.get("scenes", []))]
        self._publish()

    async def _sync_stream(self) -> None:
        answer = await self.request("GetStreamStatus")
        active = bool(answer.get("outputActive"))
        self._stream = {
            "active": active,
            "reconnecting": bool(answer.get("outputReconnecting")),
        }
        self._stream_clock.set(answer.get("outputDuration") or 0, active)
        self._measure(answer if active else None)
        self._publish()

    def _measure(self, answer: Optional[dict[str, Any]]) -> None:
        """Bitrate and dropped frames, from two successive byte counts."""
        if answer is None:
            self._health = self._last_bytes = None
            return
        now, sent = time.monotonic(), int(answer.get("outputBytes") or 0)
        kbps = 0.0
        if self._last_bytes is not None:
            before, previous = self._last_bytes
            if now - before < 0.5:
                return  # too close to the last sample to mean anything
            kbps = max(0.0, (sent - previous) * 8 / 1000 / (now - before))
        self._last_bytes = (now, sent)
        total = answer.get("outputTotalFrames") or 0
        dropped = answer.get("outputSkippedFrames") or 0
        self._health = {
            "kbps": round(kbps),
            "dropped": round(100 * dropped / total, 1) if total else 0.0,
            "congestion": round(float(answer.get("outputCongestion") or 0), 2),
        }

    async def _sync_record(self) -> None:
        answer = await self.request("GetRecordStatus")
        active, paused = bool(answer.get("outputActive")), bool(answer.get("outputPaused"))
        self._record = {"active": active, "paused": paused}
        self._record_clock.set(answer.get("outputDuration") or 0, active and not paused)
        self._publish()

    async def _sync_inputs(self) -> None:
        listed = (await self.request("GetInputList")).get("inputs", [])
        found = await asyncio.gather(*(self._read_input(item) for item in listed))
        self._inputs = {item["name"]: item for item in found if item is not None}
        self._publish()

    async def _read_input(self, item: dict[str, Any]) -> Optional[dict[str, Any]]:
        name = item["inputName"]
        volume = await self._optional("GetInputVolume", {"inputName": name})
        if volume is None:
            return None  # an image or a text source: nothing to mix
        mute = await self._optional("GetInputMute", {"inputName": name}) or {}
        monitor = await self._optional("GetInputAudioMonitorType", {"inputName": name}) or {}
        kind = item.get("unversionedInputKind") or item.get("inputKind") or ""
        return {
            "name": name,
            "kind": kind,
            # Mic / desktop / app capture, as opposed to a media file or browser
            # source that merely happens to have a soundtrack.
            "device": any(k in kind for k in obs_config._AUDIO_DEVICE_KINDS),
            "mic": _is_mic(kind),
            "db": round(volume.get("inputVolumeDb", 0.0), 1),
            "muted": bool(mute.get("inputMuted")),
            "output": _MONITOR_NAMES.get(monitor.get("monitorType", ""), "stream"),
        }

    def _on_event(self, kind: str, data: dict[str, Any]) -> None:
        if kind == "InputVolumeMeters":
            self.meters = {
                entry["inputName"]: _levels(entry.get("inputLevelsMul") or [])
                for entry in data.get("inputs", [])
                if entry.get("inputName")
            }
            self.meters_seq += 1
            return

        known = self._inputs.get(data.get("inputName", ""))
        if kind == "CurrentProgramSceneChanged":
            self._scene = data.get("sceneName")
        elif kind == "InputMuteStateChanged" and known:
            known["muted"] = bool(data.get("inputMuted"))
        elif kind == "InputVolumeChanged" and known:
            known["db"] = round(data.get("inputVolumeDb", 0.0), 1)
        elif kind == "InputAudioMonitorTypeChanged" and known:
            known["output"] = _MONITOR_NAMES.get(data.get("monitorType", ""), "stream")
        elif kind == "ReplayBufferStateChanged":
            self._replay = bool(data.get("outputActive"))
        elif kind == "VirtualcamStateChanged":
            self._vcam = bool(data.get("outputActive"))
        elif kind == "StreamStateChanged":
            self._spawn(self._sync_stream())
            return
        elif kind == "RecordStateChanged":
            self._spawn(self._sync_record())
            return
        elif kind in ("SceneListChanged", "SceneNameChanged"):
            self._spawn(self._sync_scenes())
            return
        elif kind in ("InputCreated", "InputRemoved", "InputNameChanged"):
            self._spawn(self._sync_inputs())
            return
        elif kind == "CurrentSceneCollectionChanged":
            self._spawn(self._sync_all())
            return
        else:
            return
        self._publish()

    async def _poll(self) -> None:
        """Stream health has no event of its own; also hang up when unwatched."""
        idle_since: Optional[float] = None
        while True:
            await asyncio.sleep(POLL_S)
            if self._wanted():
                idle_since = None
            else:
                idle_since = idle_since or time.monotonic()
                if time.monotonic() - idle_since > IDLE_S and self._ws is not None:
                    await self._ws.close()
                    return
            if self._stream["active"]:
                try:
                    await self._sync_stream()
                except ObsError:
                    pass  # one missed sample; the socket closing ends this task

    # -- meters --------------------------------------------------------------

    def _subscriptions(self) -> int:
        return _BASE_EVENTS | (_VOLUME_METERS if self._meter_listeners else 0)

    def _resubscribe(self) -> None:
        if self._ws is not None:
            message = {"op": 3, "d": {"eventSubscriptions": self._subscriptions()}}
            self._spawn(self._ws.send(json.dumps(message)))

    def watch_meters(self) -> None:
        """OBS sends levels 20 times a second: only ask while they are on screen."""
        self._meter_listeners += 1
        if self._meter_listeners == 1:
            self._resubscribe()

    def unwatch_meters(self) -> None:
        self._meter_listeners = max(0, self._meter_listeners - 1)
        if self._meter_listeners == 0:
            self.meters = {}
            self._resubscribe()

    # -- what the rest of the app uses ----------------------------------------

    def snapshot(self) -> dict[str, Any]:
        inputs = sorted(
            self._inputs.values(),
            key=lambda i: (not i["mic"], not i["device"], i["name"].lower()),
        )
        return {
            "connected": self._connected,
            "address": self._address,
            "error": None if self._connected else self._error,
            "version": self._version,
            "scene": self._scene,
            "scenes": self._scenes,
            "stream": {
                **self._stream,
                "duration_ms": self._stream_clock.ms,
                "health": self._health,
            },
            "record": {**self._record, "duration_ms": self._record_clock.ms},
            "replay": self._replay,
            "vcam": self._vcam,
            "inputs": inputs,
            "panic": self._panic is not None,
        }

    def _publish(self) -> None:
        """Coalesce the burst of events a single OBS change can trigger."""
        if self._publish_handle is not None or (self._ws is not None and not self._connected):
            return  # already queued, or still filling in the first picture

        def send() -> None:
            self._publish_handle = None
            broadcast("obs_state", **self.snapshot())

        self._publish_handle = asyncio.get_running_loop().call_later(0.03, send)

    async def ensure(self, timeout: float = 5.0) -> dict[str, Any]:
        """Connect if needed and return the state; raises ``ObsOffline``."""
        self._hold()
        if not self._connected:
            assert self._ready is not None and self._wake is not None
            self._ready.clear()
            self._wake.set()
            try:
                await asyncio.wait_for(self._ready.wait(), timeout)
            except asyncio.TimeoutError:
                pass
        if not self._connected:
            raise ObsOffline(self._error or "OBS ne répond pas")
        return self.snapshot()

    async def set_input(
        self,
        name: str,
        muted: Optional[bool] = None,
        db: Optional[float] = None,
        output: Optional[str] = None,
    ) -> None:
        await self.ensure()
        if muted is not None:
            await self.request("SetInputMute", {"inputName": name, "inputMuted": muted})
        if db is not None:
            level = max(-100.0, min(26.0, db))
            await self.request("SetInputVolume", {"inputName": name, "inputVolumeDb": level})
        if output is not None:
            await self.request(
                "SetInputAudioMonitorType",
                {"inputName": name, "monitorType": MONITOR[output]},
            )

    async def panic(self, on: bool) -> dict[str, Any]:
        """Silence everything the audience hears, then restore exactly that."""
        await self.ensure()
        if on and self._panic is None:
            heard = [
                i["name"]
                for i in self._inputs.values()
                if not i["muted"] and i["output"] != "headphones"
            ]
            self._panic = heard
            await self._mute_many(heard, True)
        elif not on and self._panic is not None:
            silenced, self._panic = self._panic, None
            await self._mute_many(silenced, False)
        self._publish()
        return self.snapshot()

    async def _mute_many(self, names: list[str], muted: bool) -> None:
        await asyncio.gather(
            *(
                self._optional("SetInputMute", {"inputName": n, "inputMuted": muted})
                for n in names
            )
        )


class _AuthRefused(Exception):
    pass


def _levels(channels: list[list[float]]) -> list[float]:
    """[left, right, before the fader] peaks in dB, from OBS's linear levels.

    The third value ignores the fader and the mute, which is how the Deck can
    notice you talking into a muted mic.
    """
    if not channels:
        return [METER_FLOOR_DB] * 3
    left, right = channels[0], channels[1] if len(channels) > 1 else channels[0]
    return [_to_db(left[1]), _to_db(right[1]), _to_db(max(c[2] for c in channels))]


def _reason(exc: BaseException) -> str:
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return "OBS ne répond pas"
    if isinstance(exc, OSError):
        return "OBS fermé ou WebSocket désactivé"
    if isinstance(exc, ImportError):
        return "le module websockets n’est pas installé"
    return obs_config._reason(exc)


link = ObsLink()
