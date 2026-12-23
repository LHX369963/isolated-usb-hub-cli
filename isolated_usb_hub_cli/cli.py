"""Command-line interface for the 6-port isolated programmable USB hub."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Sequence

from .client import ALL_MASK, PORT_COUNT, HubClient, HubError, discover_ports, mask_to_ports


def _parse_channel(value: str) -> int:
    try:
        ch = int(value, 10)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid channel: {value!r}") from exc
    if not 1 <= ch <= PORT_COUNT:
        raise argparse.ArgumentTypeError(f"channel must be 1..{PORT_COUNT}, got {ch}")
    return ch


def _parse_mask(value: str) -> int:
    try:
        mask = int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid mask: {value!r}") from exc
    if not 0 <= mask <= ALL_MASK:
        raise argparse.ArgumentTypeError(f"mask must be 0..{ALL_MASK} (0x3F), got {value}")
    return mask


def _print_state(port: str, mask: int, as_json: bool) -> None:
    ports = mask_to_ports(mask)
    if as_json:
        print(
            json.dumps(
                {
                    "port": port,
                    "mask": f"0x{mask:02X}",
                    "mask_int": mask,
                    "ports": {str(k): v for k, v in ports.items()},
                }
            )
        )
        return
    summary = "  ".join(f"P{ch}:{'ON' if state else 'OFF'}" for ch, state in ports.items())
    print(f"STATE 0x{mask:02X}  {summary}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hubctl",
        description="Control the 6-port isolated programmable USB hub.",
    )
    parser.add_argument("-p", "--port", help="CDC serial port (or set HUBCTL_PORT)")
    parser.add_argument("-t", "--timeout", type=float, default=0.5, help="serial timeout in seconds")
    parser.add_argument("--json", action="store_true", help="emit JSON output")

    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("ports", help="list detected isolated USB hub ports")
    sub.add_parser("status", help="read current port switch state (default)")

    p_on = sub.add_parser("on", help="enable one or more ports (1..6)")
    p_on.add_argument("channels", nargs="+", type=_parse_channel)

    p_off = sub.add_parser("off", help="disable one or more ports (1..6)")
    p_off.add_argument("channels", nargs="+", type=_parse_channel)

    p_toggle = sub.add_parser("toggle", help="toggle one or more ports (1..6)")
    p_toggle.add_argument("channels", nargs="+", type=_parse_channel)

    p_cycle = sub.add_parser("cycle", help="power-cycle one or more ports (1..6)")
    p_cycle.add_argument("channels", nargs="+", type=_parse_channel)
    p_cycle.add_argument(
        "-w", "--wait", type=float, default=1.0, help="off duration in seconds (default: 1.0)"
    )

    p_set = sub.add_parser("set", help="set 6-bit port mask (0..63 / 0x00..0x3F)")
    p_set.add_argument("mask", type=_parse_mask)

    p_all = sub.add_parser("all", help="enable or disable all 6 ports")
    p_all.add_argument("state", choices=("on", "off"))

    sub.add_parser("reboot", help="reboot the hub MCU")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    cmd = args.cmd or "status"

    try:
        if cmd == "ports":
            ports = discover_ports()
            if args.json:
                print(
                    json.dumps(
                        [
                            {
                                "device": p.device,
                                "description": p.description,
                                "product": p.product,
                                "serial_number": p.serial_number,
                            }
                            for p in ports
                        ]
                    )
                )
            elif not ports:
                print("no isolated USB hub found", file=sys.stderr)
                return 1
            else:
                for p in ports:
                    extra = p.product or p.description
                    sn = f" sn={p.serial_number}" if p.serial_number else ""
                    print(f"{p.device}  {extra}{sn}")
            return 0

        with HubClient(port=args.port, timeout=args.timeout) as hub:
            if cmd == "status":
                mask = hub.get_mask()
            elif cmd == "set":
                mask = hub.set_mask(args.mask)
            elif cmd == "all":
                mask = hub.set_all(args.state == "on")
            elif cmd in ("on", "off"):
                enabled = cmd == "on"
                if len(args.channels) == 1:
                    mask = hub.set_port(args.channels[0], enabled)
                else:
                    cur = hub.get_mask()
                    bits = 0
                    for ch in args.channels:
                        bits |= 1 << (ch - 1)
                    target = (cur | bits) if enabled else (cur & ~bits)
                    mask = hub.set_mask(target)
            elif cmd == "toggle":
                cur = hub.get_mask()
                bits = 0
                for ch in args.channels:
                    bits |= 1 << (ch - 1)
                mask = hub.set_mask(cur ^ bits)
            elif cmd == "cycle":
                cur = hub.get_mask()
                bits = 0
                for ch in args.channels:
                    bits |= 1 << (ch - 1)
                hub.set_mask(cur & ~bits)
                if args.wait > 0:
                    time.sleep(args.wait)
                mask = hub.set_mask(cur | bits)
            elif cmd == "reboot":
                reply = hub.reboot()
                if args.json:
                    print(json.dumps({"port": hub.port, "reply": reply}))
                else:
                    print(reply)
                return 0
            else:
                parser.error(f"unknown command: {cmd}")

            _print_state(hub.port, mask, args.json)
            return 0
    except HubError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
