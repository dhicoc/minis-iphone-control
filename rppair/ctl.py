#!/usr/bin/env python3
"""ctl.py — drive a paired iOS 27 device from the Minis shell (no iCTRL, no computer).

    python3 ctl.py --udid <UDID> launch com.apple.calculator
    python3 ctl.py --udid <UDID> shot /var/minis/workspace/s.png
    python3 ctl.py --udid <UDID> tap 0.5 0.5          # normalised 0..1
    python3 ctl.py --udid <UDID> ax                   # accessibility element dump

Several commands may be chained in one run (one tunnel): launch X shot a.png tap .5 .5 shot b.png
"""
import argparse, asyncio, sys
from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
from pymobiledevice3.remote.core_device.app_service import AppServiceService
from pymobiledevice3.remote.core_device.screen_capture_service import ScreenCaptureService
from pymobiledevice3.remote.core_device.hid_service import IndigoHIDService


def preflight(host, port):
    """The control channel is only reachable through the loopback VPN (Quantumult X's local loopback)."""
    import socket
    try:
        socket.create_connection((host, port), timeout=3).close()
    except OSError as e:
        sys.exit(f"cannot reach {host}:{port} ({e}).\n"
                 "Turn on the local loopback in Quantumult X (the 10.7.0.1 loopback VPN), then retry.")


async def run(a):
    preflight(a.host, a.port)
    async with UserspaceRsdTunnel(serial=a.udid, remotepairing_address=(a.host, a.port)) as rsd:
        cmds = list(a.cmds)
        while cmds:
            c = cmds.pop(0)
            if c == "launch":
                async with AppServiceService(rsd) as s:
                    print("launch:", await s.launch_application(cmds.pop(0)))
                await asyncio.sleep(1.5)
            elif c == "shot":
                path = cmds.pop(0)
                async with ScreenCaptureService(rsd) as s:
                    r = await s.capture_screenshot()
                open(path, "wb").write(r["image"])
                print("shot:", path, len(r["image"]), "bytes")
            elif c == "tap":
                x, y = float(cmds.pop(0)), float(cmds.pop(0))
                hid = IndigoHIDService(rsd)
                await hid.connect()
                try:
                    await hid.tap(x, y)
                finally:
                    await hid.close()
                print("tap:", x, y)
                await asyncio.sleep(0.4)
            elif c == "wait":
                await asyncio.sleep(float(cmds.pop(0)))
            else:
                sys.exit(f"unknown command {c}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="10.7.0.1"); ap.add_argument("--port", type=int, default=49152)
    ap.add_argument("--udid", required=True)
    ap.add_argument("cmds", nargs="+")
    asyncio.run(run(ap.parse_args()))
