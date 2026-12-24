#!/usr/bin/env python3
"""probe.py — bring up an RSD tunnel over an already-paired RemotePairing device.

Chain: pair-verify -> createListener -> TLS-PSK -> CDTunnel -> RSD handshake.

pymobiledevice3's own Bonjour discovery cannot be used inside the Minis shell
(no multicast), so the device's ``_remotepairing._tcp`` address is obtained with
``minis-bonjour connect`` and passed in directly:

    minis-bonjour browse _remotepairing._tcp --compact
    minis-bonjour connect "<identifier>" --type _remotepairing._tcp --compact
    python3 probe.py --address 127.0.0.1:57008
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

import pymobiledevice3.remote.tunnel_service as _ts
from pymobiledevice3.remote.tunnel_service import (
    RemotePairingTunnelService,
    TunnelProtocol,
    start_tunnel,
)


# No /dev/net/tun in the Minis shell: use the pure-Python userspace stack.
_ts.USE_USERSPACE_TUNNEL = True


async def run(address: str, udid: str) -> int:
    host, _, port = address.partition(":")
    service = RemotePairingTunnelService(remote_identifier=udid, hostname=host, port=int(port))

    # Pair-Verify first: it derives the encryption key the tunnel handshake needs.
    await service.connect(autopair=False)
    print("pair-verify ok")

    async with start_tunnel(service, protocol=TunnelProtocol.TCP) as tunnel:
        print("tunnel up:")
        for field in ("address", "addresses", "port", "server_address", "rsd_port", "mtu", "udid"):
            if hasattr(tunnel, field):
                print(f"  {field}: {getattr(tunnel, field)}")
        print(f"  raw: {tunnel!r}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--address", required=True, help="HOST:PORT of the RemotePairing control channel")
    parser.add_argument("--udid", required=True, help="device UDID (selects the pairing record)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    return asyncio.run(run(args.address, args.udid))


if __name__ == "__main__":
    sys.exit(main())
