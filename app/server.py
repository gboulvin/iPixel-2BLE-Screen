"""API HTTP et page web."""
import asyncio
import json
import logging
import os
import re
from pathlib import Path

from aiohttp import web
from PIL import ImageColor, UnidentifiedImageError

from . import protocol as p
from . import render
from .panel import BleLink, PanelError, SimLink
from .wall import Wall

STATIC = Path(__file__).parent / "static"
MAC = re.compile(r"([0-9A-F]{2}:){5}[0-9A-F]{2}")
WALL, PREVIEW = web.AppKey("wall", dict), web.AppKey("preview", dict)


def simulated() -> bool:
    return os.environ.get("SIMULATE") == "1"


def config_file() -> Path:
    return Path(os.environ.get("DATA_DIR", "/data")) / "config.json"


def check_config(panels, layout) -> dict:
    if not isinstance(panels, list) or not all(isinstance(a, str) for a in panels):
        raise ValueError("panels doit être une liste d'adresses")
    panels = [a.strip().upper() for a in panels if a.strip()]
    if any(not MAC.fullmatch(a) for a in panels) or len(set(panels)) != len(panels):
        raise ValueError("adresses attendues : AA:BB:CC:DD:EE:FF, toutes différentes")
    if layout not in ("horizontal", "vertical"):
        raise ValueError("layout : horizontal ou vertical")
    return {"panels": panels, "layout": layout}


def load_config() -> dict:
    """Le réglage fait dans la page web l'emporte sur les variables d'environnement."""
    if config_file().exists():
        saved = json.loads(config_file().read_text())
        return check_config(saved["panels"], saved["layout"])
    return check_config(os.environ.get("PANELS", "").split(","), os.environ.get("LAYOUT", "horizontal"))


def make_wall(config: dict) -> Wall:
    return Wall(config["panels"], config["layout"], SimLink if simulated() else BleLink)


async def body(request) -> dict:
    data = await request.json()
    if not isinstance(data, dict):
        raise ValueError("un objet JSON est attendu")
    return data


@web.middleware
async def errors(request, handler):
    try:
        return await handler(request)
    except PanelError as err:
        return web.json_response({"error": str(err)}, status=502)
    except (ValueError, KeyError, TypeError, UnidentifiedImageError) as err:
        return web.json_response({"error": f"requête invalide : {err}"}, status=400)


async def show(request, make_animation) -> web.Response:
    wall = request.app[WALL]["wall"]
    await wall.connect()  # la taille totale n'est connue qu'une fois connecté
    anim = await asyncio.to_thread(make_animation, wall.size)
    await wall.show(anim)
    request.app[PREVIEW]["gif"] = await asyncio.to_thread(render.to_gif, anim)
    return web.json_response({"ok": True, "size": wall.size, "frames": len(anim.frames)})


async def post_text(request):
    data = await body(request)
    message = str(data["text"])
    if not message.strip():
        raise ValueError("texte vide")
    options = {k: data[k] for k in ("color", "background", "mode") if k in data}
    for key in ("color", "background"):
        if key in options:
            ImageColor.getrgb(options[key])
    if options.get("mode", "auto") not in ("auto", "static", "scroll"):
        raise ValueError("mode : auto, static ou scroll")
    speed = float(data.get("speed", 40))
    if not 5 <= speed <= 200:
        raise ValueError("speed : de 5 à 200 pixels par seconde")
    return await show(request, lambda size: render.text(message, size, speed=speed, **options))


async def post_image(request):
    fit = request.query.get("fit", "contain")
    if fit not in ("contain", "cover", "stretch"):
        raise ValueError("fit : contain, cover ou stretch")
    if request.content_type.startswith("multipart/"):
        data = (await request.post())["file"].file.read()
    else:
        data = await request.read()
    return await show(request, lambda size: render.image(data, size, fit))


async def post_brightness(request):
    value = int((await body(request))["value"])
    if not 1 <= value <= 100:
        raise ValueError("value : de 1 à 100")
    await request.app[WALL]["wall"].command(p.BRIGHTNESS, value)
    return web.json_response({"ok": True})


async def post_power(request):
    on = (await body(request))["on"]
    if not isinstance(on, bool):
        raise ValueError("on : true ou false")
    await request.app[WALL]["wall"].command(p.POWER, on)
    return web.json_response({"ok": True})


async def post_clear(request):
    await request.app[WALL]["wall"].clear()
    return web.json_response({"ok": True})


async def post_disconnect(request):
    await request.app[WALL]["wall"].disconnect()
    return web.json_response({"ok": True})


async def post_identify(request):
    """Affiche 1, 2... sur chaque écran pour vérifier leur ordre."""
    wall = request.app[WALL]["wall"]
    await wall.connect()
    gifs = [render.to_gif(render.text(str(i + 1), x.size)) for i, x in enumerate(wall.panels)]
    await wall.show_each(gifs, animated=False)
    return web.json_response({"ok": True})


async def post_config(request):
    data = await body(request)
    config = check_config(data["panels"], data["layout"])
    await request.app[WALL]["wall"].disconnect()
    config_file().parent.mkdir(parents=True, exist_ok=True)
    config_file().write_text(json.dumps(config))
    request.app[WALL]["wall"] = make_wall(config)
    return web.json_response(config)


async def get_status(request):
    wall = request.app[WALL]["wall"]
    return web.json_response({
        "layout": wall.layout,
        "panels": [{"address": x.address, "connected": x.link.connected,
                    "size": x.size if x.code is not None else None} for x in wall.panels],
    })


async def get_scan(request):
    if simulated():
        return web.json_response([{"address": f"AA:BB:CC:DD:EE:0{i}", "name": f"LED_BLE_SIM{i}", "rssi": -50} for i in (1, 2)])
    from bleak import BleakScanner
    from bleak.exc import BleakError

    try:
        async with BleLink._connecting:
            found = await BleakScanner.discover(timeout=8, return_adv=True)
    except (BleakError, OSError) as err:
        raise PanelError(f"Bluetooth indisponible : {err}") from err
    return web.json_response([
        {"address": d.address, "name": adv.local_name or d.name, "rssi": adv.rssi}
        for d, adv in found.values() if "LED_BLE" in (adv.local_name or d.name or "")
    ])


async def get_preview(request):
    gif = request.app[PREVIEW].get("gif")
    if gif is None:
        raise web.HTTPNotFound()
    return web.Response(body=gif, content_type="image/gif", headers={"Cache-Control": "no-store"})


async def index(request):
    return web.FileResponse(STATIC / "index.html")


async def on_cleanup(app):
    await app[WALL]["wall"].disconnect()


def make_app() -> web.Application:
    app = web.Application(middlewares=[errors], client_max_size=10 * 1024 * 1024)
    app[WALL], app[PREVIEW] = {"wall": make_wall(load_config())}, {}
    app.on_cleanup.append(on_cleanup)
    app.add_routes([
        web.get("/", index), web.get("/api/status", get_status), web.get("/api/scan", get_scan),
        web.get("/api/preview.gif", get_preview),
        web.post("/api/text", post_text), web.post("/api/image", post_image),
        web.post("/api/brightness", post_brightness), web.post("/api/power", post_power),
        web.post("/api/clear", post_clear), web.post("/api/identify", post_identify),
        web.post("/api/disconnect", post_disconnect), web.post("/api/config", post_config),
    ])
    return app


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    web.run_app(make_app(), port=int(os.environ.get("PORT", "8080")))
