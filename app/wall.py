"""Plusieurs écrans vus comme un seul."""
import asyncio
import logging

from . import protocol as p
from .panel import BleLink, Panel, PanelError
from .render import Animation, layout_boxes, to_gif

log = logging.getLogger(__name__)
SYNC_SLOT = 1  # emplacement mémoire utilisé (et écrasé) sur chaque écran pour les animations
BLANK_SECONDS = 0.4


class Wall:
    def __init__(self, addresses: list[str], layout: str, link_class=BleLink):
        self.panels = [Panel(a, link_class, i + 1) for i, a in enumerate(addresses)]
        self.layout = layout
        self.lock = asyncio.Lock()

    def only(self, number: int) -> "Wall":
        """Le même mur réduit à un seul écran (connexion et verrou partagés)."""
        view = Wall([], self.layout)
        view.panels, view.lock = [self.panels[number - 1]], self.lock
        return view

    @property
    def size(self) -> tuple[int, int]:
        boxes = self._boxes()
        return max(b[2] for b in boxes), max(b[3] for b in boxes)

    @property
    def expected_size(self) -> tuple[int, int]:
        """Taille connue, ou supposée (écrans 64x16) tant qu'on ne s'est pas connecté."""
        sizes = [x.size if x.code is not None else (64, 16) for x in self.panels] or [(64, 16)] * 2
        boxes = layout_boxes(sizes, self.layout)
        return max(b[2] for b in boxes), max(b[3] for b in boxes)

    def _boxes(self):
        return layout_boxes([panel.size for panel in self.panels], self.layout)

    async def _all(self, action) -> None:
        """Lance action(écran, rang) partout en parallèle, avec un second essai après reconnexion."""
        async def attempt(i: int, panel: Panel) -> None:
            for last in (False, True):
                try:
                    await panel.connect()
                    await action(panel, i)
                    return
                except Exception as err:
                    reason = "pas de réponse" if isinstance(err, TimeoutError) else str(err) or repr(err)
                    log.warning("%s : %s", panel.address, reason)
                    try:
                        await panel.close()
                    except Exception as close_err:
                        log.debug("fermeture de %s : %r", panel.address, close_err)
                    if last:
                        raise PanelError(f"écran {panel.number} ({panel.address}) : {reason}") from err

        if not self.panels:
            raise PanelError("aucun écran configuré")
        results = await asyncio.gather(*(attempt(i, x) for i, x in enumerate(self.panels)), return_exceptions=True)
        errors = [r for r in results if isinstance(r, BaseException)]
        if errors:
            raise PanelError(" ; ".join(map(str, errors)))

    async def connect(self) -> None:
        async def nothing(panel, i):
            pass
        async with self.lock:
            await self._all(nothing)

    async def show(self, anim: Animation) -> None:
        gifs = await asyncio.to_thread(lambda: [to_gif(anim, box) for box in self._boxes()])
        await self.show_each(gifs, animated=not anim.still)

    async def show_each(self, gifs: list[bytes], animated: bool) -> None:
        async with self.lock:
            slot = SYNC_SLOT if animated else p.SLOT_NOW
            await self._all(lambda panel, i: panel.upload(gifs[i], slot))
            if animated:
                # Tout est déjà dans les écrans : il ne reste que des ordres très courts, simultanés.
                # Éteindre puis rallumer relance l'animation au début, partout en même temps.
                await self._all(lambda panel, i: panel.burst(p.show_slot(slot)))
                await self._all(lambda panel, i: panel.blank(True))
                await asyncio.sleep(BLANK_SECONDS)
                await self._all(lambda panel, i: panel.blank(False))

    async def command(self, cmd: int, value: int) -> None:
        async with self.lock:
            await self._all(lambda panel, i: panel.command(cmd, bytes([value])))

    async def clear(self) -> None:
        async with self.lock:
            await self._all(lambda panel, i: panel.blank(True))

    async def disconnect(self) -> None:
        async with self.lock:
            await asyncio.gather(*(x.close() for x in self.panels), return_exceptions=True)
