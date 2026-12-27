"""The live OBS link and the scene import, against a small fake OBS.

The fake speaks just enough obs-websocket v5 for what the link relies on: the
password handshake, a handful of requests, and the events they trigger.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json

import pytest

PASSWORD = "secret"
_CHALLENGE = {"salt": "salty", "challenge": "prove it"}


def _expected_auth() -> str:
    def digest(text: str) -> str:
        return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()

    return digest(digest(PASSWORD + _CHALLENGE["salt"]) + _CHALLENGE["challenge"])


class FakeObs:
    def __init__(self) -> None:
        self.scenes = ["Caméra", "Jeu", "Pause"]
        self.scene = "Caméra"
        self.streaming = False
        self.inputs = {
            "Mic/Aux": {"kind": "wasapi_input_capture", "db": -4.5, "muted": False,
                        "monitor": "OBS_MONITORING_TYPE_NONE"},
            "Discord": {"kind": "wasapi_process_output_capture", "db": 0.0, "muted": False,
                        "monitor": "OBS_MONITORING_TYPE_MONITOR_ONLY"},
            "Musique": {"kind": "ffmpeg_source", "db": -20.0, "muted": True,
                        "monitor": "OBS_MONITORING_TYPE_NONE"},
            "Logo": {"kind": "image_source"},
        }
        self.sockets: set = set()
        self.subscriptions: list[int] = []

    async def __aenter__(self) -> "FakeObs":
        from websockets.asyncio.server import serve

        self.server = await serve(
            self._client, "127.0.0.1", 0, subprotocols=["obswebsocket.json"]
        )
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_exc) -> None:
        self.server.close()
        await self.server.wait_closed()

    async def _client(self, ws) -> None:
        await ws.send(json.dumps({"op": 0, "d": {"rpcVersion": 1, "authentication": _CHALLENGE}}))
        identify = json.loads(await ws.recv())["d"]
        if identify.get("authentication") != _expected_auth():
            await ws.close(4009, "Authentication failed.")
            return
        self.subscriptions.append(identify["eventSubscriptions"])
        await ws.send(json.dumps({"op": 2, "d": {"negotiatedRpcVersion": 1}}))
        self.sockets.add(ws)
        try:
            async for raw in ws:
                message = json.loads(raw)
                if message["op"] == 3:
                    self.subscriptions.append(message["d"]["eventSubscriptions"])
                    continue
                await self._answer(ws, message["d"])
        finally:
            self.sockets.discard(ws)

    async def emit(self, kind: str, data: dict) -> None:
        for ws in list(self.sockets):
            await ws.send(json.dumps({"op": 5, "d": {"eventType": kind, "eventData": data}}))

    async def _answer(self, ws, request: dict) -> None:
        kind, args = request["requestType"], request.get("requestData") or {}
        source = self.inputs.get(args.get("inputName", ""), {})
        answer: dict | None = {}
        event = None
        if kind == "GetVersion":
            answer = {"obsVersion": "31.0.0"}
        elif kind == "GetSceneList":
            # Bottom-up, as OBS does.
            answer = {
                "currentProgramSceneName": self.scene,
                "scenes": [{"sceneName": n} for n in reversed(self.scenes)],
            }
        elif kind == "GetStreamStatus":
            answer = {"outputActive": self.streaming, "outputDuration": 5000}
        elif kind == "GetRecordStatus":
            answer = {"outputActive": False, "outputDuration": 0}
        elif kind == "GetInputList":
            answer = {
                "inputs": [
                    {"inputName": n, "unversionedInputKind": i["kind"]}
                    for n, i in self.inputs.items()
                ]
            }
        elif kind.startswith(("GetInput", "SetInput")) and "db" not in source:
            answer = None  # not an audio source
        elif kind == "GetInputVolume":
            answer = {"inputVolumeDb": source["db"]}
        elif kind == "GetInputMute":
            answer = {"inputMuted": source["muted"]}
        elif kind == "GetInputAudioMonitorType":
            answer = {"monitorType": source["monitor"]}
        elif kind == "SetInputMute":
            source["muted"] = args["inputMuted"]
            event = ("InputMuteStateChanged", args)
        elif kind == "SetInputVolume":
            source["db"] = args["inputVolumeDb"]
            event = ("InputVolumeChanged", args)
        elif kind == "SetInputAudioMonitorType":
            source["monitor"] = args["monitorType"]
            event = ("InputAudioMonitorTypeChanged", args)
        else:
            answer = None

        status = {"result": answer is not None, "code": 100 if answer is not None else 604}
        if answer is None:
            status["comment"] = "refused"
        reply = {
            "requestType": kind,
            "requestId": request["requestId"],
            "requestStatus": status,
            "responseData": answer or None,
        }
        await ws.send(json.dumps({"op": 7, "d": reply}))
        if event:
            await self.emit(*event)


def run(monkeypatch, scenario, password: str = PASSWORD) -> None:
    """Run ``scenario(fake, link)`` with a fresh link pointed at a fake OBS."""
    from app.services import obs, obs_link

    async def main() -> None:
        async with FakeObs() as fake:
            monkeypatch.setattr(
                obs, "_connection", lambda endpoint=None: ("127.0.0.1", fake.port, password)
            )
            link = obs_link.ObsLink()
            link.start()
            try:
                await asyncio.wait_for(scenario(fake, link), 15)
            finally:
                await link.stop()

    asyncio.run(main())


async def _until(check) -> None:
    for _ in range(200):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition never met")


def _by_name(link) -> dict:
    return {i["name"]: i for i in link.snapshot()["inputs"]}


# -- link --------------------------------------------------------------------


def test_link_mirrors_scenes_and_audio_inputs(monkeypatch):
    async def scenario(fake, link):
        state = await link.ensure()
        assert (state["connected"], state["version"], state["scene"]) == (True, "31.0.0", "Caméra")
        assert state["scenes"] == ["Caméra", "Jeu", "Pause"]
        # Mic first, then devices, then the rest; an image has no strip.
        assert [i["name"] for i in state["inputs"]] == ["Mic/Aux", "Discord", "Musique"]
        assert _by_name(link)["Discord"]["output"] == "headphones"

        await fake.emit("CurrentProgramSceneChanged", {"sceneName": "Jeu"})
        await _until(lambda: link.snapshot()["scene"] == "Jeu")

        fake.streaming = True
        await fake.emit("StreamStateChanged", {"outputActive": True})
        await _until(lambda: link.snapshot()["stream"]["active"])
        assert link.snapshot()["stream"]["duration_ms"] >= 5000

    run(monkeypatch, scenario)


def test_wrong_password_is_reported(monkeypatch):
    from app.services.obs_link import ObsOffline

    async def scenario(_fake, link):
        with pytest.raises(ObsOffline, match="mot de passe"):
            await link.ensure()
        assert link.snapshot()["connected"] is False

    run(monkeypatch, scenario, password="nope")


def test_link_comes_back_after_obs_drops_it(monkeypatch):
    from app.services import obs_link

    monkeypatch.setattr(obs_link, "RETRY_S", 0.05)

    async def scenario(fake, link):
        await link.ensure()
        for ws in list(fake.sockets):
            await ws.close()
        await _until(lambda: not link.snapshot()["connected"])
        await _until(lambda: link.snapshot()["connected"])

    run(monkeypatch, scenario)


def test_mixer_controls_reach_obs(monkeypatch):
    async def scenario(fake, link):
        await link.set_input("Mic/Aux", db=-12.0, muted=True, output="both")
        assert fake.inputs["Mic/Aux"]["db"] == -12.0
        assert fake.inputs["Mic/Aux"]["muted"] is True
        assert fake.inputs["Mic/Aux"]["monitor"].endswith("MONITOR_AND_OUTPUT")
        await _until(lambda: _by_name(link)["Mic/Aux"]["output"] == "both")

    run(monkeypatch, scenario)


def test_panic_restores_only_what_it_muted(monkeypatch):
    async def scenario(fake, link):
        await link.panic(True)
        # Discord never reaches the audience, so it keeps playing for you.
        assert [fake.inputs[n]["muted"] for n in ("Mic/Aux", "Discord", "Musique")] == [
            True, False, True,
        ]
        await link.panic(True)  # a double press must not forget what to restore
        await link.panic(False)
        # Musique was muted before the panic: it stays muted.
        assert [fake.inputs[n]["muted"] for n in ("Mic/Aux", "Discord", "Musique")] == [
            False, False, True,
        ]

    run(monkeypatch, scenario)


def test_levels_are_only_requested_while_watched(monkeypatch):
    from app.services.obs_link import _VOLUME_METERS

    async def scenario(fake, link):
        await link.ensure()
        assert not fake.subscriptions[-1] & _VOLUME_METERS
        link.watch_meters()
        await _until(lambda: fake.subscriptions[-1] & _VOLUME_METERS)
        await fake.emit(
            "InputVolumeMeters",
            {"inputs": [{"inputName": "Mic/Aux", "inputLevelsMul": [[0.1, 0.0, 0.5], [0, 0, 0.1]]}]},
        )
        # Muted (nothing after the fader) but someone is talking (before it).
        await _until(lambda: link.meters.get("Mic/Aux") == [-60.0, -60.0, -6.0])
        link.unwatch_meters()
        await _until(lambda: not fake.subscriptions[-1] & _VOLUME_METERS)

    run(monkeypatch, scenario)


# -- scene import ------------------------------------------------------------


@pytest.fixture()
def scenes(client, monkeypatch):
    """The scenes OBS reports, as a list the test can change."""
    from app.services.obs_link import link

    names = ["Caméra", "Jeu", "Pause"]

    async def ensure():
        return {"scenes": list(names)}

    monkeypatch.setattr(link, "ensure", ensure)
    return names


def _import(client) -> dict:
    response = client.post("/api/obs/import-scenes", json={})
    assert response.status_code == 200, response.text
    return response.json()


def _tiles(client, page_id) -> list[dict]:
    return [s["tile"] for s in client.get(f"/api/pages/{page_id}/tiles").json() if s["tile"]]


def test_import_creates_one_tile_per_scene(client, scenes):
    result = _import(client)
    tiles = _tiles(client, result["page_id"])
    assert [t["action"]["params"]["args"]["sceneName"] for t in tiles] == scenes
    assert [t["action"]["icon"] for t in tiles] == ["video-camera", "game-controller", "coffee"]
    # Tile copies only: the catalog must not fill up with scenes.
    assert not {"Caméra", "Jeu"} & {a["label"] for a in client.get("/api/actions").json()}


def test_import_again_keeps_the_users_changes(client, scenes):
    page_id = _import(client)["page_id"]
    first = _tiles(client, page_id)[0]
    client.patch(f"/api/tiles/{first['id']}", json={"custom_label": "Moi", "row": 2, "col": 4})
    client.patch(f"/api/pages/{page_id}", json={"name": "Ma régie"})

    scenes.append("Invités")
    scenes.remove("Pause")
    again = _import(client)

    assert (again["page_id"], again["added"], again["stale"]) == (page_id, ["Invités"], ["Pause"])
    labels = {t["custom_label"] or t["action"]["label"]: (t["row"], t["col"])
              for t in _tiles(client, page_id)}
    assert labels["Moi"] == (2, 4)
    assert labels["Invités"] == (0, 0)  # the slot the moved tile left free
    assert "Pause" in labels  # reported, never deleted


def test_import_grows_the_page_then_opens_another(client, scenes):
    page_id = _import(client)["page_id"]
    scenes.extend(f"Scène {n}" for n in range(20))
    assert _import(client)["new_pages"] == []
    assert len(_tiles(client, page_id)) == 23

    scenes.extend(f"Plus {n}" for n in range(20))
    result = _import(client)
    assert len(_tiles(client, page_id)) == 36
    assert [len(_tiles(client, p)) for p in result["new_pages"]] == [7]


def test_import_without_obs_says_why(client, monkeypatch):
    from app.services import obs

    monkeypatch.setattr(obs, "_connection", lambda endpoint=None: ("127.0.0.1", 1, ""))
    response = client.post("/api/obs/import-scenes", json={})
    assert response.status_code == 503
    assert "OBS" in response.json()["detail"]
