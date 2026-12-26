import asyncio
import io
import json
import re
from pathlib import Path

import numpy as np
import pytest
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image, ImageSequence

from app import protocol as p
from app import effects, render, server
from app.panel import PanelError, SimLink
from app.templates import TEMPLATES
from app.wall import Wall

A, B = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


def shown(wall):
    """Recompose les images réellement affichées, à chaque instant (pas de 10 ms)."""
    timelines = []
    for panel in wall.panels:
        ticks = []
        with Image.open(io.BytesIO(panel.link.showing)) as gif:
            for f in ImageSequence.Iterator(gif):
                ticks += [f.convert("RGB")] * (f.info["duration"] // 10)
        timelines.append(ticks)
    return timelines


@pytest.mark.parametrize("layout,size", [("horizontal", (128, 16)), ("vertical", (64, 32))])
def test_scroll_is_continuous_across_panels(layout, size):
    async def run():
        wall = Wall([A, B], layout, SimLink)
        await wall.connect()
        assert wall.size == size
        anim = effects.compose(size, text="Température extérieure : 21 °C, ça chauffe !", color="#ff8800")
        assert not anim.still
        await wall.show(anim)
        expected = [f for f, d in zip(anim.frames, anim.delays) for _ in range(d // 10)]
        left, right = shown(wall)
        assert len(left) == len(right) == len(expected)
        for want, *tiles in zip(expected, left, right):
            for box, tile in zip(wall._boxes(), tiles):
                assert want.crop(box).tobytes() == tile.tobytes()
        # le départ commun n'est donné qu'une fois tous les envois finis
        shows = [t for x in wall.panels for t, c, _ in x.link.events if c == p.SHOW_SLOTS]
        uploads = [t for x in wall.panels for t, c, _ in x.link.events if c == p.GIF]
        assert min(shows) >= max(uploads)
        diy = [[b[0] for _, c, b in x.link.events if c == p.DIY] for x in wall.panels]
        assert diy == [[1, 0], [1, 0]]
    asyncio.run(run())


def test_still_is_split_and_not_stored():
    async def run():
        wall = Wall([A, B], "horizontal", SimLink)
        await wall.connect()
        img = Image.new("RGB", (128, 16), "red")
        img.paste("blue", (64, 0, 128, 16))
        buf = io.BytesIO(); img.save(buf, "PNG")
        await wall.show(render.image(buf.getvalue(), wall.size))
        colors = [x.link.frames()[0].getpixel((5, 5)) for x in wall.panels]
        assert colors == [(255, 0, 0), (0, 0, 255)]
        assert all(not x.link.slots for x in wall.panels)
    asyncio.run(run())


def test_known_packets():
    # octets relevés sur un vrai 64x16 (documentation woutvde/ipixel)
    assert p.packet(p.BRIGHTNESS, bytes([50])).hex() == "0500048032"
    assert p.show_slot(1).hex() == "07000880010001"
    head = p.gif_packets(b"x" * 238, 101, 4096)[0][:15]
    assert head[:9].hex() == "fd00030000ee000000" and head[13:].hex() == "0265"


def test_dead_panel_is_named_and_link_retried():
    class Dead(SimLink):
        tries = 0
        async def connect(self):
            Dead.tries += 1
            raise OSError("hors de portée")

    async def run():
        wall = Wall([A, B], "horizontal", SimLink)
        wall.panels[1].link = Dead(B, None)
        with pytest.raises(PanelError, match=f"écran 2 .{B}.*hors de portée"):
            await wall.connect()
        assert Dead.tries == 2
    asyncio.run(run())


def test_http_api(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMULATE", "1")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("PANELS", raising=False)

    async def run():
        async with TestClient(TestServer(server.make_app())) as c:
            assert (await c.post("/api/text", json={"text": "x"})).status == 502  # rien de configuré
            r = await c.post("/api/config", json={"panels": [A, B], "layout": "horizontal"})
            assert r.status == 200
            r = await c.post("/api/text", json={"text": "21 °C"})
            assert await r.json() == {"ok": True, "size": [128, 16], "frames": 1}
            for path, data in [("brightness", {"value": 40}), ("power", {"on": True}), ("clear", {}),
                               ("identify", {}), ("disconnect", {})]:
                assert (await c.post(f"/api/{path}", json=data)).status == 200, path
            for path, data in [("text", {}), ("text", {"text": "a", "color": "zz"}), ("text", {"text": "a", "speed": 0}),
                               ("brightness", {"value": 0}), ("config", {"panels": ["x"], "layout": "horizontal"}),
                               ("image", {"pas": "une image"})]:
                assert (await c.post(f"/api/{path}", json=data)).status == 400, (path, data)
            assert (await c.get("/api/preview.gif")).content_type == "image/gif"
        assert server.load_config() == {"panels": [A, B], "layout": "horizontal"}
    asyncio.run(run())


@pytest.mark.parametrize("size", [(128, 16), (64, 32)])
def test_every_template_renders_and_loops(size):
    for name, (_, _, options) in TEMPLATES.items():
        anim = effects.compose(size, **options)
        assert len(anim.frames) <= render.MAX_FRAMES and anim.frames[0].size == size, name
        assert any(np.asarray(f).any() for f in anim.frames), f"{name} : tout est noir"


def lit(image):
    return {tuple(c) for c in np.asarray(image).reshape(-1, 3)} - {(0, 0, 0)}


def test_multicolor():
    size = (128, 16)
    assert lit(effects.compose(size, text="[red]A[blue]B[/]C", color="#00ff00").frames[0]) == {
        (255, 0, 0), (0, 0, 255), (0, 255, 0)}
    assert len(lit(effects.compose(size, text="ABC", fill="letters").frames[0])) == 3
    assert len(lit(effects.compose(size, text="Arc en ciel", fill="gradient").frames[0])) > 20
    # des crochets qui ne sont pas une couleur restent du texte
    assert effects.Strip("[salon]", 16).count == 7
    assert effects.Strip("❤️", 16).count == 1


@pytest.mark.parametrize("effect", effects.EFFECTS)
@pytest.mark.parametrize("mode", effects.MODES)
@pytest.mark.parametrize("border", ["none", "chase"])
def test_all_combinations(effect, mode, border):
    for text in ("Court", "Un texte bien trop long pour tenir\nsur deux lignes"):
        effects.compose((64, 32), text=text, effect=effect, mode=mode, border=border)


def test_typewriter_reveals_letters():
    frames = effects.compose((128, 16), text="Bonjour", effect="typewriter").frames
    amount = [np.asarray(f).any(axis=2).sum() for f in frames]
    assert amount == sorted(amount) and amount[0] < amount[-1] and amount[-1] == amount[-10]


def test_library_and_templates_http(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMULATE", "1")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PANELS", f"{A},{B}")
    frames = [Image.new("RGB", (20, 20), c) for c in ("red", "blue")]
    buf = io.BytesIO()
    frames[0].save(buf, "GIF", save_all=True, append_images=frames[1:], duration=200)

    async def run():
        async with TestClient(TestServer(server.make_app())) as c:
            assert (await c.put("/api/library/chat", data=buf.getvalue())).status == 200
            assert (await c.put("/api/library/faux", data=b"rien")).status == 400
            assert (await c.put("/api/library/..%2Fconfig.json", data=buf.getvalue())).status in (400, 404)
            assert await (await c.get("/api/library")).json() == ["chat"]
            assert (await c.get("/api/library/chat")).status == 200
            r = await c.post("/api/library/chat/show?fit=cover")
            assert (await r.json())["frames"] == 2
            r = await c.post("/api/text", json={"text": "Miaou", "image": "chat"})
            assert (await r.json())["frames"] > 1
            wall = c.server.app[server.WALL]["wall"]
            assert (255, 0, 0) in {f.getpixel((5, 5)) for f in wall.panels[0].link.frames()}
            assert (await c.post("/api/text", json={"text": "x", "image": "chien"})).status == 400
            assert (await c.post("/api/text", json={"scene": "fire"})).status == 200
            assert (await c.post("/api/text", json={"text": "x", "effect": "nope"})).status == 400
            assert (await c.post("/api/template", json={"name": "colis", "text": "Colis de Léa"})).status == 200
            assert (await c.post("/api/template", json={"name": "zzz"})).status == 400
            assert (await c.get("/api/template/feu.gif")).content_type == "image/gif"
            assert (await c.post("/api/render", json={"text": "a"})).content_type == "image/gif"
            assert len(await (await c.get("/api/templates")).json()) == len(TEMPLATES)
            assert (await c.delete("/api/library/chat")).status == 200
            assert await (await c.get("/api/library")).json() == []
    asyncio.run(run())


def test_typewriter_keeps_cursor_visible_on_long_text():
    strip = effects.Strip("Un texte vraiment trop long", 16)
    assert strip.width > 128 and strip.ends == sorted(strip.ends) and strip.ends[0] > 0


def test_single_screen(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMULATE", "1")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PANELS", f"{A},{B}")

    async def run():
        async with TestClient(TestServer(server.make_app())) as c:
            assert (await c.post("/api/text", json={"text": "A", "background": "red"})).status == 200
            one, two = (x.link for x in c.server.app[server.WALL]["wall"].panels)
            before, count = one.showing, len(one.events)
            r = await c.post("/api/text", json={"text": "B", "background": "blue", "screen": 2})
            assert (await r.json())["size"] == [64, 16]
            assert two.frames()[0].getpixel((0, 0)) == (0, 0, 255)
            for path, data in [("brightness", {"value": 10, "screen": 2}), ("power", {"on": False, "screen": "2"}),
                               ("template?screen=2", {"name": "feu"}), ("clear?screen=2", {})]:
                assert (await c.post(f"/api/{path}", json=data)).status == 200, path
            assert one.showing == before and len(one.events) == count  # l'écran 1 n'a rien reçu
            for bad in (0, 3, "x"):
                assert (await c.post("/api/text", json={"text": "x", "screen": bad})).status == 400
    asyncio.run(run())


def test_documented_examples(monkeypatch, tmp_path):
    """Chaque exemple JSON de docs/API.md doit être accepté."""
    monkeypatch.setenv("SIMULATE", "1")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PANELS", f"{A},{B}")
    doc = (Path(__file__).parent.parent / "docs" / "API.md").read_text()
    examples = re.findall(r"```http\nPOST (\S+)\n+(\{.*?\})\n```", doc, re.S)
    assert len(examples) >= 10

    async def run():
        async with TestClient(TestServer(server.make_app())) as c:
            buf = io.BytesIO()
            Image.new("RGB", (16, 16), "red").save(buf, "PNG")
            assert (await c.put("/api/library/chat", data=buf.getvalue())).status == 200
            for path, data in examples:
                r = await c.post(path, json=json.loads(data))
                assert r.status == 200, (path, data, await r.text())
            for name in TEMPLATES:
                assert f"`{name}`" in doc, name
    asyncio.run(run())
