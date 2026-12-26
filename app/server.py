"""API HTTP et page web."""
import asyncio
import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path

from aiohttp import web
from PIL import ImageColor, UnidentifiedImageError

from . import protocol as p
from . import effects, render
from .panel import BleLink, PanelError, SimLink
from .templates import TEMPLATES
from .wall import Wall

STATIC = Path(__file__).parent / "static"
MAC = re.compile(r"([0-9A-F]{2}:){5}[0-9A-F]{2}")
NAME = re.compile(r"[\w-]{1,40}")
WALL, PREVIEW = web.AppKey("wall", dict), web.AppKey("preview", dict)
RENDERING = web.AppKey("rendering", asyncio.Semaphore)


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


def target(request, data: dict | None = None) -> Wall:
    """Tout le mur, ou un seul écran si « screen » est donné (corps JSON ou ?screen=1)."""
    wall = request.app[WALL]["wall"]
    screen = (data or {}).get("screen", request.query.get("screen", "all"))
    if screen == "all":
        return wall
    count = len(wall.panels)
    if str(screen) not in map(str, range(1, count + 1)):
        raise ValueError(f"screen : all, ou un numéro de 1 à {count}")
    return wall.only(int(screen))


async def show(request, make_animation, data: dict | None = None) -> web.Response:
    wall = target(request, data)
    await wall.connect()  # la taille exacte n'est connue qu'une fois connecté
    anim = await asyncio.to_thread(make_animation, wall.size)
    await wall.show(anim)
    request.app[PREVIEW]["gif"] = await asyncio.to_thread(render.to_gif, anim)
    return web.json_response({"ok": True, "size": wall.size, "frames": len(anim.frames)})


def choice(name: str, value, allowed) -> str:
    if value not in allowed:
        raise ValueError(f"{name} : {', '.join(allowed)}")
    return value


def text_options(data: dict) -> dict:
    """Vérifie les options reçues et les traduit pour effects.compose."""
    options = {"text": str(data.get("text", ""))}
    if len(options["text"]) > effects.MAX_TEXT:
        raise ValueError(f"texte trop long (maximum {effects.MAX_TEXT} caractères)")
    for key, allowed in (("mode", effects.MODES), ("effect", effects.EFFECTS), ("fill", effects.FILLS),
                         ("border", effects.BORDERS), ("scene", effects.SCENES)):
        if data.get(key):
            options[key] = choice(key, data[key], allowed)
    for key in ("color", "background", "border_color"):
        if key in data:
            ImageColor.getrgb(data[key])
            options[key] = data[key]
    if data.get("colors"):
        if not isinstance(data["colors"], list) or not 2 <= len(data["colors"]) <= 8:
            raise ValueError("colors : liste de 2 à 8 couleurs")
        for color in data["colors"]:
            ImageColor.getrgb(color)
        options["colors"] = data["colors"]
    if "speed" in data:
        options["speed"] = float(data["speed"])
        if not 5 <= options["speed"] <= 200:
            raise ValueError("speed : de 5 à 200 pixels par seconde")
    if data.get("image"):
        options["image"] = library_file(data["image"]).read_bytes()
    if not options["text"].strip() and not options.get("scene"):
        raise ValueError("il faut un texte ou un fond animé (scene)")
    return options


def template_options(data: dict) -> dict:
    """Options d'un modèle, que la requête peut modifier (text, color...)."""
    name = data["name"]
    if name not in TEMPLATES:
        raise ValueError(f"modèle inconnu : {name}")
    return text_options({**TEMPLATES[name][2], **{k: v for k, v in data.items() if k != "name"}})


def build(options: dict, size) -> render.Animation:
    options = dict(options)
    if source := options.pop("image", None):
        inner = size[1] - (2 if options.get("border", "none") != "none" else 0)
        options["picture"] = render.thumbnail(render.load(source), (size[0] // 2, inner))
    return effects.compose(size, **options)


async def post_text(request):
    data = await body(request)
    options = text_options(data)
    return await show(request, lambda size: build(options, size), data)


async def post_template(request):
    data = await body(request)
    options = template_options(data)
    return await show(request, lambda size: build(options, size), data)


async def post_render(request):
    """Aperçu sans envoi aux écrans. Avec name : un modèle ; sinon : comme /api/text."""
    data = await body(request)
    options = template_options(data) if "name" in data else text_options(data)
    size = target(request, data).expected_size
    gif = await asyncio.to_thread(lambda: render.to_gif(build(options, size)))
    return web.Response(body=gif, content_type="image/gif")


@lru_cache(maxsize=2 * len(TEMPLATES))
def template_gif(name: str, size: tuple[int, int]) -> bytes:
    return render.to_gif(build(template_options({"name": name}), size))


async def get_template_gif(request):
    size = request.app[WALL]["wall"].expected_size
    async with request.app[RENDERING]:  # un à la fois, pour ménager un Raspberry Pi
        gif = await asyncio.to_thread(template_gif, request.match_info["name"], size)
    return web.Response(body=gif, content_type="image/gif")


async def get_templates(request):
    return web.json_response([{"name": n, "title": t, "category": c, "text": o.get("text", "")}
                              for n, (t, c, o) in TEMPLATES.items()])


async def uploaded(request) -> bytes:
    if request.content_type.startswith("multipart/"):
        return (await request.post())["file"].file.read()
    return await request.read()


async def post_image(request):
    fit = choice("fit", request.query.get("fit", "contain"), render.FITS)
    data = await uploaded(request)
    return await show(request, lambda size: render.image(data, size, fit))


# --- Bibliothèque d'images ---

def library_file(name) -> Path:
    path = library_path(name)
    if not path.exists():
        raise ValueError(f"image inconnue : {name}")
    return path


def library_path(name) -> Path:
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("nom d'image : lettres, chiffres, - et _ (40 au maximum)")
    return config_file().parent / "library" / name


async def get_library(request):
    folder = config_file().parent / "library"
    return web.json_response(sorted(f.name for f in folder.iterdir()) if folder.exists() else [])


async def get_library_image(request):
    data = library_file(request.match_info["name"]).read_bytes()
    gif = await asyncio.to_thread(lambda: render.to_gif(render.thumbnail(render.load(data), (128, 64))))
    return web.Response(body=gif, content_type="image/gif", headers={"Cache-Control": "no-cache"})


async def put_library_image(request):
    path = library_path(request.match_info["name"])
    data = await uploaded(request)
    await asyncio.to_thread(render.load, data)  # refuse ce qui n'est pas une image
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return web.json_response({"ok": True})


async def delete_library_image(request):
    library_file(request.match_info["name"]).unlink()
    return web.json_response({"ok": True})


async def show_library_image(request):
    fit = choice("fit", request.query.get("fit", "contain"), render.FITS)
    data = library_file(request.match_info["name"]).read_bytes()
    return await show(request, lambda size: render.image(data, size, fit))


async def post_brightness(request):
    data = await body(request)
    value = int(data["value"])
    if not 1 <= value <= 100:
        raise ValueError("value : de 1 à 100")
    await target(request, data).command(p.BRIGHTNESS, value)
    return web.json_response({"ok": True})


async def post_power(request):
    data = await body(request)
    on = data["on"]
    if not isinstance(on, bool):
        raise ValueError("on : true ou false")
    await target(request, data).command(p.POWER, on)
    return web.json_response({"ok": True})


async def post_clear(request):
    await target(request).clear()
    return web.json_response({"ok": True})


async def post_disconnect(request):
    await request.app[WALL]["wall"].disconnect()
    return web.json_response({"ok": True})


async def post_identify(request):
    """Affiche 1, 2... sur chaque écran pour vérifier leur ordre."""
    wall = request.app[WALL]["wall"]
    await wall.connect()
    gifs = [render.to_gif(effects.compose(x.size, text=str(i + 1))) for i, x in enumerate(wall.panels)]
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
    app[RENDERING] = asyncio.Semaphore(1)
    app.on_cleanup.append(on_cleanup)
    app.add_routes([
        web.get("/", index), web.get("/api/status", get_status), web.get("/api/scan", get_scan),
        web.get("/api/preview.gif", get_preview),
        web.get("/api/templates", get_templates), web.get("/api/template/{name}.gif", get_template_gif),
        web.post("/api/template", post_template), web.post("/api/render", post_render),
        web.get("/api/library", get_library), web.get("/api/library/{name}", get_library_image),
        web.put("/api/library/{name}", put_library_image), web.delete("/api/library/{name}", delete_library_image),
        web.post("/api/library/{name}/show", show_library_image),
        web.post("/api/text", post_text), web.post("/api/image", post_image),
        web.post("/api/brightness", post_brightness), web.post("/api/power", post_power),
        web.post("/api/clear", post_clear), web.post("/api/identify", post_identify),
        web.post("/api/disconnect", post_disconnect), web.post("/api/config", post_config),
    ])
    return app


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    web.run_app(make_app(), port=int(os.environ.get("PORT", "8080")))
