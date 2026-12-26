"""Trames du protocole BLE iPixel (petit-boutiste : u16 longueur, u16 commande, données)."""
import zlib
from datetime import datetime

WRITE_UUID = "0000fa02-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000fa03-0000-1000-8000-00805f9b34fb"

HANDSHAKE, BRIGHTNESS, SHOW_SLOTS = 0x8001, 0x8004, 0x8008
DIY, POWER, GIF = 0x0104, 0x0107, 0x0003

ACK_FAIL, ACK_OK, ACK_DONE = 0, 1, 3
SLOT_NOW = 101  # « afficher sans enregistrer »

# Code renvoyé par l'écran -> (largeur, hauteur)
SIZES = {
    0x00: (64, 64), 0x80: (64, 64), 0x81: (32, 32), 0x82: (32, 16), 0x83: (64, 16),
    0x84: (96, 16), 0x85: (64, 20), 0x86: (128, 32), 0x87: (144, 16), 0x88: (192, 16),
    0x89: (48, 24), 0x8A: (64, 32), 0x8B: (96, 32), 0x8C: (128, 32), 0x8D: (96, 32),
    0x8E: (160, 32), 0x8F: (192, 32), 0x90: (256, 32), 0x91: (320, 32), 0x92: (384, 32),
    0x93: (448, 32), 0x94: (16, 16),
}


def packet(cmd: int, payload: bytes = b"") -> bytes:
    return (len(payload) + 4).to_bytes(2, "little") + cmd.to_bytes(2, "little") + payload


def handshake(now: datetime) -> bytes:
    return packet(HANDSHAKE, bytes([now.hour, now.minute, now.second, 0]))


def show_slot(slot: int) -> bytes:
    return packet(SHOW_SLOTS, bytes([1, 0, slot]))


def frame_size(code: int) -> int:
    return 12288 if code in (0x00, 0x80, 0x81) else 4096


def gif_packets(gif: bytes, slot: int, size: int) -> list[bytes]:
    """Découpe un GIF en trames ; chacune doit être acquittée avant la suivante."""
    head = len(gif).to_bytes(4, "little") + zlib.crc32(gif).to_bytes(4, "little") + bytes([2, slot])
    return [
        packet(GIF, bytes([0 if pos == 0 else 2]) + head + gif[pos:pos + size])
        for pos in range(0, len(gif), size)
    ]
