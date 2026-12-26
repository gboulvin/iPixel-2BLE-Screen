"""Connexion à un écran, et écran simulé pour les essais sans matériel."""
import asyncio
import io
import logging
import zlib
from datetime import datetime

from PIL import Image, ImageSequence

from . import protocol as p

log = logging.getLogger(__name__)


class PanelError(Exception):
    pass


class BleLink:
    """Liaison Bluetooth réelle (BlueZ de l'hôte, via D-Bus)."""

    # BlueZ n'accepte qu'une recherche à la fois : les connexions se font une par une.
    _connecting = asyncio.Lock()

    def __init__(self, address: str, on_notify):
        self.address, self.on_notify, self.client = address, on_notify, None

    @property
    def connected(self) -> bool:
        return self.client is not None and self.client.is_connected

    async def connect(self) -> None:
        from bleak import BleakClient, BleakScanner

        async with self._connecting:
            device = await BleakScanner.find_device_by_address(self.address, timeout=15)
            if device is None:
                raise PanelError("introuvable (éteint, hors de portée ou déjà connecté au téléphone ?)")
            client = BleakClient(device, timeout=20)
            await client.connect()
        self.client = client
        await client.start_notify(p.NOTIFY_UUID, lambda _, data: self.on_notify(bytes(data)))

    async def write(self, data: bytes, response: bool) -> None:
        char = self.client.services.get_characteristic(p.WRITE_UUID)
        if char is None:
            raise PanelError("ce périphérique n'est pas un écran iPixel")
        size = min(max(char.max_write_without_response_size, 20), 244)
        for pos in range(0, len(data), size):
            await self.client.write_gatt_char(char, data[pos:pos + size], response=response)

    async def close(self) -> None:
        client, self.client = self.client, None
        if client is not None:
            await client.disconnect()


class SimLink:
    """Faux écran 64x16 : réassemble et vérifie les trames, puis les acquitte comme le vrai."""

    def __init__(self, address: str, on_notify):
        self.address, self.on_notify = address, on_notify
        self.connected = False
        self.buffer, self.upload = b"", b""
        self.slots: dict[int, bytes] = {}
        self.showing: bytes | None = None
        self.events: list[tuple[float, int, bytes]] = []

    async def connect(self) -> None:
        self.connected = True

    async def close(self) -> None:
        self.connected = False

    async def write(self, data: bytes, response: bool) -> None:
        for pos in range(0, len(data), 244):
            self.buffer += data[pos:pos + 244]
            await asyncio.sleep(0)
        while len(self.buffer) >= 2:
            size = int.from_bytes(self.buffer[:2], "little")
            if len(self.buffer) < size:
                break
            pkt, self.buffer = self.buffer[:size], self.buffer[size:]
            self._handle(int.from_bytes(pkt[2:4], "little"), pkt[4:])

    def _handle(self, cmd: int, body: bytes) -> None:
        self.events.append((asyncio.get_running_loop().time(), cmd, body[:16]))
        if cmd == p.HANDSHAKE:
            self.on_notify(bytes.fromhex("0b00018083241800000100"))
            return
        status = p.ACK_OK
        if cmd == p.GIF:
            total, crc, slot = int.from_bytes(body[1:5], "little"), int.from_bytes(body[5:9], "little"), body[10]
            self.upload = (b"" if body[0] == 0 else self.upload) + body[11:]
            if len(self.upload) >= total:
                status = p.ACK_DONE if zlib.crc32(self.upload) == crc else p.ACK_FAIL
                if status == p.ACK_DONE and slot == p.SLOT_NOW:
                    self.showing = self.upload
                elif status == p.ACK_DONE:
                    self.slots[slot] = self.upload
        elif cmd == p.SHOW_SLOTS:
            self.showing = self.slots.get(body[2])
        self.on_notify(p.packet(cmd, bytes([status])))

    def frames(self) -> list[Image.Image]:
        with Image.open(io.BytesIO(self.showing)) as gif:
            return [f.convert("RGB") for f in ImageSequence.Iterator(gif)]


class Panel:
    def __init__(self, address: str, link_class=BleLink, number: int = 1):
        self.address, self.number = address, number
        self.link = link_class(address, self._notified)
        self.replies: asyncio.Queue[bytes] = asyncio.Queue()
        self.code: int | None = None
        self.blanked = False

    @property
    def size(self) -> tuple[int, int]:
        return p.SIZES[self.code]

    def _notified(self, data: bytes) -> None:
        self.replies.put_nowait(data)

    async def _request(self, pkt: bytes, *, response=True, timeout=8.0) -> bytes:
        while not self.replies.empty():
            self.replies.get_nowait()
        await self.link.write(pkt, response)
        async with asyncio.timeout(timeout):
            while True:
                reply = await self.replies.get()
                if reply[2:4] == pkt[2:4]:
                    return reply

    async def command(self, cmd: int, payload: bytes) -> None:
        reply = await self._request(p.packet(cmd, payload))
        if len(reply) == 5 and reply[4] == p.ACK_FAIL:
            raise PanelError(f"commande 0x{cmd:04x} refusée")

    async def connect(self) -> None:
        if self.link.connected:
            return
        await self.link.connect()
        self.blanked = False
        reply = await self._request(p.handshake(datetime.now()))
        if len(reply) < 5 or reply[4] not in p.SIZES:
            raise PanelError(f"modèle inconnu (réponse {reply.hex()})")
        if len(reply) >= 11 and reply[10] == 1:
            raise PanelError("protégé par mot de passe : retirez-le dans l'application officielle")
        self.code = reply[4]
        log.info("%s connecté : %dx%d", self.address, *self.size)

    async def upload(self, gif: bytes, slot: int) -> None:
        if self.blanked:
            await self.blank(False)
        for pkt in p.gif_packets(gif, slot, p.frame_size(self.code)):
            status = (await self._request(pkt, response=False))[4]
            if status == p.ACK_FAIL:
                raise PanelError("image refusée par l'écran")
        if status != p.ACK_DONE:
            raise PanelError("envoi incomplet")

    async def blank(self, on: bool) -> None:
        await self.burst(p.packet(p.DIY, bytes([on])))
        self.blanked = on

    async def burst(self, pkt: bytes) -> None:
        """Commande courte envoyée au plus vite ; confirmée si l'écran ne répond pas."""
        try:
            await self._request(pkt, response=False, timeout=1.0)
        except TimeoutError:
            await self.link.write(pkt, True)

    async def close(self) -> None:
        await self.link.close()
