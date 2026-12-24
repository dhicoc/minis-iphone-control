#!/usr/bin/env python3
"""rsd.py — list the RSD services of a paired iOS 27 device, no root, no TUN.

remotepairingd resets connections that come from the device's own 127.0.0.1, so the
control channel is reached through the local loopback-VPN address (10.7.0.1, the
LocalDevVPN / MLoc convention). The tunnel itself is the pure-Python userspace stack.
"""
import argparse, asyncio, sys
from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel

ARGS = None
KEYS = ("remoteAXService", "dtuhidd", "screencapture", "appservice", "lockdown.remote.trusted")


async def run(host: str, port: int, udid: str) -> int:
    async with UserspaceRsdTunnel(serial=udid, remotepairing_address=(host, port)) as rsd:
        props = rsd.peer_info.get("Properties", {})
        print("device:", props.get("ProductType"), props.get("OSVersion"), props.get("UniqueDeviceID"))
        names = sorted(rsd.peer_info.get("Services", {}))
        print(f"{len(names)} RSD services")
        if ARGS.all:
            print("\n".join("   " + n for n in names))
        for key in KEYS:
            hits = [n for n in names if key.lower() in n.lower()]
            print(f"  {key}: {hits if hits else 'MISSING'}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="10.7.0.1")
    ap.add_argument("--port", type=int, default=49152)
    ap.add_argument("--udid", required=True)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    ARGS = a
    sys.exit(asyncio.run(run(a.host, a.port, a.udid)))
