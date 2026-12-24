#!/usr/bin/env python3
"""ddi.py — show Developer Disk Image state through the RSD tunnel."""
import argparse, asyncio, sys
from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
from pymobiledevice3.services.mobile_image_mounter import MobileImageMounterService


async def run(host, port, udid):
    async with UserspaceRsdTunnel(serial=udid, remotepairing_address=(host, port)) as rsd:
        m = MobileImageMounterService(lockdown=rsd)
        try:
            print("developer mode / images:")
            for t in ("Personalized", "Developer", "Cryptex"):
                try:
                    r = await m.copy_devices() if t == "Personalized" else None
                    if r is not None:
                        print(" ", t, "devices:", r)
                except Exception as e:
                    print(" ", t, "err:", repr(e))
            try:
                print("  is_image_mounted(Personalized):", await m.is_image_mounted("Personalized"))
            except Exception as e:
                print("  is_image_mounted err:", repr(e))
        finally:
            await m.close()
    return 0

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="10.7.0.1"); ap.add_argument("--port", type=int, default=49152)
    ap.add_argument("--udid", required=True)
    a = ap.parse_args()
    sys.exit(asyncio.run(run(a.host, a.port, a.udid)))
