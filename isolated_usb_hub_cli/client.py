"""USB CDC ACM transport and protocol client for the isolated USB hub."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

import serial
from serial.tools import list_ports

VID = 0x0483
PID = 0x5740
PORT_COUNT = 6
ALL_MASK = (1 << PORT_COUNT) - 1
ENV_PORT = "HUBCTL_PORT"


class HubError(RuntimeError):
    """Raised when hub discovery or command execution fails."""


@dataclass(frozen=True)
class HubPortInfo:
    device: str
    description: str
    serial_number: str | None
    product: str | None


def discover_ports() -> list[HubPortInfo]:
    """Return all connected STM32 CDC ports matching the isolated USB hub."""
    matches: list[HubPortInfo] = []
    for info in sorted(list_ports.comports(), key=lambda p: p.device):
        if info.vid == VID and info.pid == PID:
            matches.append(
                HubPortInfo(
                    device=info.device,
                    description=info.description or "",
                    serial_number=info.serial_number,
                    product=info.product,
                )
            )
    preferred = [
        p
        for p in matches
        if "isolated hub" in (p.product or "").lower()
        or "isolated hub" in p.description.lower()
    ]
    return preferred or matches


def resolve_port(port: str | None = None) -> str:
    """Resolve an explicit, env-configured, or auto-discovered hub CDC port."""
    chosen = port or os.environ.get(ENV_PORT)
    if chosen:
        return chosen
    matches = discover_ports()
    if not matches:
        raise HubError(
            f"isolated USB hub not found (expected USB {VID:04x}:{PID:04x}); "
            "pass -p/--port or set HUBCTL_PORT"
        )
    if len(matches) > 1:
        devices = ", ".join(p.device for p in matches)
        raise HubError(f"multiple hub ports found ({devices}); specify -p/--port")
    return matches[0].device


def mask_to_ports(mask: int) -> dict[int, bool]:
    """Expand a 6-bit mask into {1: bool, ..., 6: bool}."""
    return {ch: bool(mask & (1 << (ch - 1))) for ch in range(1, PORT_COUNT + 1)}


def _parse_state(reply: str) -> int:
    if reply.startswith("STATE "):
        return int(reply.split(None, 1)[1], 0) & ALL_MASK
    raise HubError(f"unexpected hub reply: {reply!r}")


class HubClient:
    """Line-oriented ASCII client for the isolated USB hub firmware."""

    def __init__(self, port: str | None = None, timeout: float = 0.5) -> None:
        self.port = resolve_port(port)
        self.timeout = timeout
        self._ser: serial.Serial | None = None

    def __enter__(self) -> HubClient:
        try:
            self._ser = serial.Serial(self.port, 115200, timeout=self.timeout)
        except OSError as exc:
            raise HubError(f"failed to open {self.port}: {exc}") from exc
        time.sleep(0.03)
        self._ser.reset_input_buffer()
        return self

    def __exit__(self, *_: object) -> None:
        if self._ser is not None:
            self._ser.close()
            self._ser = None

    def command(self, text: str) -> str:
        if self._ser is None:
            raise HubError("HubClient is not open")
        self._ser.reset_input_buffer()
        self._ser.write((text.strip() + "\n").encode("ascii"))
        self._ser.flush()
        reply = self._ser.readline().decode("ascii", errors="replace").strip()
        if not reply:
            raise HubError(f"no reply from {self.port} for command {text!r}")
        if reply.startswith("ERR"):
            raise HubError(reply)
        return reply

    def get_mask(self) -> int:
        return _parse_state(self.command("GET"))

    def set_mask(self, mask: int) -> int:
        if not 0 <= mask <= ALL_MASK:
            raise HubError(f"mask out of range: {mask} (expected 0..{ALL_MASK})")
        return _parse_state(self.command(f"SET 0x{mask:02X}"))

    def set_port(self, channel: int, enabled: bool) -> int:
        if not 1 <= channel <= PORT_COUNT:
            raise HubError(f"channel out of range: {channel} (expected 1..{PORT_COUNT})")
        verb = "ON" if enabled else "OFF"
        return _parse_state(self.command(f"{verb} {channel}"))

    def set_all(self, enabled: bool) -> int:
        verb = "ON" if enabled else "OFF"
        return _parse_state(self.command(f"ALL {verb}"))

    def reboot(self) -> str:
        return self.command("REBOOT")
