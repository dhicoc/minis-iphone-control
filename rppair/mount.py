#!/usr/bin/env python3
"""mount.py — mount the personalized Developer Disk Image over the RSD tunnel.

Needs internet (image download + Apple TSS signing ticket) and Developer Mode on.
"""
import argparse, asyncio, sys
from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
from pymobiledevice3.services.mobile_image_mounter import auto_mount


async def run(host, port, udid):
    async with UserspaceRsdTunnel(serial=udid, remotepairing_address=(host, port)) as rsd:
        await auto_mount(rsd)
        names = sorted(rsd.peer_info.get("Services", {}))
        print("mounted; services now (before reconnect):", len(names))
    return 0

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="10.7.0.1"); ap.add_argument("--port", type=int, default=49152)
    ap.add_argument("--udid", required=True)
    a = ap.parse_args()
    sys.exit(asyncio.run(run(a.host, a.port, a.udid)))
