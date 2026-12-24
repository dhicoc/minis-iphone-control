#!/usr/bin/env python3
"""minis-rppair — OpenMinis wireless pairing for iOS 27+ (device-initiated).

Why this exists
---------------
On iOS 27 a device can start pairing *into* a computer: the computer advertises
``_remotepairing-pairable-host._tcp`` over mDNS and the user picks it under
Settings > Developer > Paired Macs, entering a 6-digit code.

Programs inside the Minis shell cannot send multicast or AWDL, so the mDNS
advertisement has to be done by the app itself:

    minis-bonjour advertise _remotepairing-pairable-host._tcp "Minis" <port>

Minis then accepts the device's TCP connection and forwards it to
``127.0.0.1:<port>``. This script only has to listen on that port and speak the
RPPairing conversation (SRP-6a pair-setup), which ``pymobiledevice3`` already
implements — no Rust toolchain, no compilation on-device.

Identity matters
----------------
The mDNS ``authTag`` is derived from ``alt_irk`` + ``identifier``, and the device
keys its trusted peers by ``identifier``. Both must be **stable across runs** or
the phone treats this host as a new one and the advertised record stops matching
the running process. So the identity is created once, written to
``$MINIS_RPPAIR_DIR/host.json`` (0600) and reused from then on.

Usage
-----
    python3 rppair.py identity            # create/show the stable host identity
    python3 rppair.py pair --port 57448   # listen for a device-initiated pairing
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import pathlib
import secrets
import sys
import uuid

from pymobiledevice3.remote.tunnel_service import PairableHost, PairableHostInfo

STATE_DIR = pathlib.Path(os.environ.get("MINIS_RPPAIR_DIR", "/var/minis/shared/minis-rppair"))
HOST_STATE = STATE_DIR / "host.json"
LOOPBACK_HINTS = {"127.0.0.1", "::1", "localhost"}


def log(msg: str = "") -> None:
    print(msg, flush=True)


def load_identity(name: str, create: bool = True) -> PairableHostInfo | None:
    """Return the persisted host identity, creating it once if needed."""
    if HOST_STATE.exists():
        try:
            saved = json.loads(HOST_STATE.read_text())
            return PairableHostInfo(
                name=saved["name"],
                model=saved["model"],
                identifier=saved["identifier"],
                alt_irk=bytes.fromhex(saved["alt_irk"]),
            )
        except Exception as exc:  # noqa: BLE001 - a broken file only costs a re-pair
            log(f"warning: {HOST_STATE} is unusable ({exc})")
            if not create:
                return None

    if not create:
        return None

    info = PairableHostInfo(name=name, identifier=str(uuid.uuid4()).upper())
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(STATE_DIR, 0o700)
    HOST_STATE.write_text(
        json.dumps(
            {
                "name": info.name,
                "model": info.model,
                "identifier": info.identifier,
                "alt_irk": info.alt_irk.hex(),
            },
            indent=2,
        )
    )
    os.chmod(HOST_STATE, 0o600)
    log(f"created a new host identity at {HOST_STATE}")
    return info


def print_advertise_command(info: PairableHostInfo, port: int) -> None:
    txt = info.mdns_txt_records()
    log("Publish this host so the phone can see it (run in another Minis shell):")
    log(f'  minis-bonjour advertise _remotepairing-pairable-host._tcp "{info.name}" {port} \\')
    for key, value in txt.items():
        log(f'      {key}="{value}"')
    log()
    log("On the phone:")
    log("  1. Settings > Privacy & Security > Developer Mode (enable, reboot if asked)")
    log("  2. Phone and this device on the same Wi-Fi network")
    log("  3. Settings > Developer > Paired Macs -> this host under Other Devices")
    log("  4. Tap it -> Pair -> enter the 6-digit code printed here")
    log()


async def handle_connection(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    info: PairableHostInfo,
    result: asyncio.Future,
) -> None:
    peer = writer.get_extra_info("peername")
    host, port = (str(peer[0]), peer[1]) if isinstance(peer, tuple) else (str(peer), 0)

    # NOTE: do NOT filter loopback peers here. minis-bonjour accepts the phone's
    # TCP connection and forwards it to us from 127.0.0.1, so every real device
    # arrives with a loopback source address. Treating it as a probe and closing
    # it was what made earlier pairing attempts fail.
    log(f"connection from {host}:{port} — starting pair-setup")
    host_obj = PairableHost(reader, writer, info)

    def pin_callback(pin: str) -> None:
        log()
        log("=" * 46)
        log(f"  Enter this code on your iPhone:  {pin}")
        log("=" * 46)
        log()

    try:
        peer_device = await host_obj.accept(pin_callback)
        record = host_obj.save_pair_record()
        log()
        log("paired with device:")
        log(f"  name:   {peer_device.name}")
        log(f"  model:  {peer_device.model}")
        log(f"  udid:   {peer_device.udid}")
        log(f"  record: {record}")
        if not result.done():
            result.set_result(record)
    except Exception as exc:  # noqa: BLE001 - keep listening so the phone can retry
        log(f"pairing attempt failed: {exc!r}")
        log("still listening — the phone may retry")
    finally:
        try:
            writer.close()
        except Exception:  # noqa: BLE001
            pass


async def run_identity(args: argparse.Namespace) -> int:
    info = load_identity(args.name)
    assert info is not None
    log(f"host identity ({HOST_STATE}, mode {oct(HOST_STATE.stat().st_mode & 0o777)}):")
    log(f"  name:       {info.name}")
    log(f"  model:      {info.model}")
    log(f"  identifier: {info.identifier}")
    log(f"  alt_irk:    {info.alt_irk.hex()}")
    log()
    print_advertise_command(info, args.port or 0)
    return 0


async def run_pair(args: argparse.Namespace) -> int:
    info = load_identity(args.name)
    assert info is not None
    print_advertise_command(info, args.port)

    result: asyncio.Future = asyncio.get_running_loop().create_future()
    server = await asyncio.start_server(
        lambda r, w: handle_connection(r, w, info, result),
        host="127.0.0.1",
        port=args.port,
    )
    bound = server.sockets[0].getsockname()[1]
    if bound != args.port:
        log(f"note: port {args.port} was busy; listening on {bound} instead")
        log("re-publish with the port above or restart Minis to free it")
    log(f"listening on 127.0.0.1:{bound} — waiting for the phone")

    async with server:
        try:
            record = await asyncio.wait_for(result, timeout=args.timeout)
        except asyncio.TimeoutError:
            log(f"timed out after {args.timeout:g}s with no device-initiated pairing")
            log("make sure Settings > Developer > Paired Macs is open on the phone")
            return 1
        except asyncio.CancelledError:
            return 130

    log(f"pairing record ready: {record}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="rppair",
        description="OpenMinis wireless pairing helper (iOS 27+ RemotePairing)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    identity = sub.add_parser("identity", help="create or show the stable host identity")
    identity.add_argument("--name", default="Minis")
    identity.add_argument("--port", type=int, default=0)

    pair = sub.add_parser("pair", help="listen for a device-initiated pairing")
    pair.add_argument("--name", default="Minis")
    pair.add_argument("--port", type=int, default=49152)
    pair.add_argument("--timeout", type=float, default=900.0)

    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        if args.command == "identity":
            return asyncio.run(run_identity(args))
        return asyncio.run(run_pair(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
