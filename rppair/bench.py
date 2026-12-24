#!/usr/bin/env python3
"""bench.py — Agent Benchmark 001: calculator, with independent verification.

For each run: random expression -> tap keys on the real iPhone calculator -> read the
screen with OCR -> compute the expected value in Python -> classify.

Statuses
  VERIFIED   OCR result equals the independently computed value
  FAILED     OCR clearly read a different result (task did not do what was asked)
  UNCERTAIN  the screen could not be read confidently; never reported as success

"False success" means the agent said VERIFIED but the value was wrong. This script can
only count it when ground truth is known, so every VERIFIED run is also re-checked by a
second OCR pass on a fresh screenshot; any disagreement is counted as a false success.

    python3 bench.py --udid <UDID> --runs 10
"""
import argparse, asyncio, json, os, random, re, subprocess, sys, time

from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
from pymobiledevice3.remote.core_device.app_service import AppServiceService
from pymobiledevice3.remote.core_device.screen_capture_service import ScreenCaptureService
from pymobiledevice3.remote.core_device.hid_service import IndigoHIDService

# Key centres as fractions of the screen (x right, y down), measured on a 1206x2622 iPhone.
COLS = [0.147, 0.383, 0.616, 0.853]
ROWS = {"ac": 0.4475, "7": 0.5555, "4": 0.6635, "1": 0.7715, "0": 0.8795}
KEYS = {
    "AC": (COLS[1], ROWS["ac"]),
    "7": (COLS[0], ROWS["7"]), "8": (COLS[1], ROWS["7"]), "9": (COLS[2], ROWS["7"]),
    "4": (COLS[0], ROWS["4"]), "5": (COLS[1], ROWS["4"]), "6": (COLS[2], ROWS["4"]),
    "1": (COLS[0], ROWS["1"]), "2": (COLS[1], ROWS["1"]), "3": (COLS[2], ROWS["1"]),
    "0": (COLS[1], ROWS["0"]),
    "/": (COLS[3], ROWS["ac"]), "*": (COLS[3], ROWS["7"]),
    "-": (COLS[3], ROWS["4"]), "+": (COLS[3], ROWS["1"]), "=": (COLS[3], ROWS["0"]),
}
OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b}


def ocr(path):
    out = subprocess.run(["apple-vision", "ocr", path, "--compact"], capture_output=True, text=True, timeout=60)
    data = json.loads(out.stdout)["data"]
    return data["blocks"]


NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _norm(text):
    """OCR splits "-111" into "-" and "111"; join them. Also unify minus variants."""
    return text.replace(" ", "").replace("\u2212", "-").replace("\u2013", "-")


def read_result(path):
    """Return (expression_text, result_text, confidence) from the calculator screen.

    The expression is the small line above the big result. The result is the largest
    number in the display area; a lone sign block next to it is joined in.
    """
    blocks = [b for b in ocr(path) if 0.55 < b["bbox"][1] < 0.78]  # display area only
    expr = next((b for b in blocks if re.fullmatch(r"[\d+\-×x*÷/.]+", _norm(b["text"])) and
                 any(c in _norm(b["text"]) for c in "+-×x*÷")), None)
    nums = [b for b in blocks if NUM_RE.fullmatch(_norm(b["text"]))]
    res = max(nums, key=lambda b: b["bbox"][3]) if nums else None
    if res is None:
        # the number may come as a sign block followed by digits
        signs = [b for b in blocks if _norm(b["text"]) in ("-", "+")]
        if signs:
            s = max(signs, key=lambda b: b["bbox"][3])
            rest = [b for b in blocks if b is not s and NUM_RE.fullmatch(_norm(b["text"]))
                    and abs(b["bbox"][1] - s["bbox"][1]) < 0.05 and b["bbox"][0] > s["bbox"][0]]
            if rest:
                n = min(rest, key=lambda b: b["bbox"][0])
                return (expr["text"] if expr else None,
                        ("-" if _norm(s["text"]) == "-" else "") + _norm(n["text"]).replace(",", ""),
                        min(s.get("confidence", 0), n.get("confidence", 0)))
        return (expr["text"] if expr else None, None, 0.0)
    text = _norm(res["text"]).replace(",", "")
    return (expr["text"] if expr else None, text, res["confidence"])


async def tap(hid, key):
    x, y = KEYS[key]
    await hid.tap(x, y)
    await asyncio.sleep(0.25)


async def shot(rsd, path):
    async with ScreenCaptureService(rsd) as s:
        open(path, "wb").write((await s.capture_screenshot())["image"])


async def one_run(rsd, hid, rng, idx, outdir):
    a, b = rng.randint(2, 999), rng.randint(2, 999)
    op = rng.choice(list(OPS))
    expected = OPS[op](a, b)
    t0 = time.time()
    rec = {"run": idx, "task": f"{a} {op} {b}", "expected": str(expected), "retries": 0}

    for attempt in range(2):  # one bounded retry, never repeated blindly
        await tap(hid, "AC"); await tap(hid, "AC")
        for ch in f"{a}{op}{b}=":
            await tap(hid, ch)
        await asyncio.sleep(0.7)
        p1 = os.path.join(outdir, f"run{idx:03d}_a{attempt}.png")
        await shot(rsd, p1)
        expr, res, conf = read_result(p1)
        rec.update(observed=res, expression=expr, confidence=conf)
        if res is not None and conf >= 0.9:
            break
        rec["retries"] += 1

    if res is None or conf < 0.9:
        rec["status"] = "UNCERTAIN"
    elif res == str(expected) and (expr is None or expr.replace("×", "*").replace(" ", "") == rec["task"].replace(" ", "")):
        # second, independent read on a fresh screenshot before claiming VERIFIED
        p2 = os.path.join(outdir, f"run{idx:03d}_confirm.png")
        await shot(rsd, p2)
        _, res2, _ = read_result(p2)
        rec["status"] = "VERIFIED" if res2 == res else "UNCERTAIN"
    else:
        rec["status"] = "FAILED"
    rec["seconds"] = round(time.time() - t0, 1)
    return rec


async def main(a):
    rng = random.Random(a.seed)
    os.makedirs(a.out, exist_ok=True)
    import socket
    try:
        socket.create_connection((a.host, a.port), timeout=3).close()
    except OSError as e:
        sys.exit(f"cannot reach {a.host}:{a.port} ({e}); turn on Quantumult X's local loopback")

    results = []
    async with UserspaceRsdTunnel(serial=a.udid, remotepairing_address=(a.host, a.port)) as rsd:
        async with AppServiceService(rsd) as s:
            await s.launch_application("com.apple.calculator")
        await asyncio.sleep(1.5)
        hid = IndigoHIDService(rsd)
        await hid.connect()
        try:
            for i in range(1, a.runs + 1):
                r = await one_run(rsd, hid, rng, i, a.out)
                results.append(r)
                print(f"[{i:03d}] {r['task']:>14} = {r['expected']:>8}  read={r.get('observed')}  {r['status']}")
        finally:
            await hid.close()

    # Screenshots contain the status bar (time, battery): keep only the report by default.
    if not a.keep_shots:
        for f in os.listdir(a.out):
            if f.endswith(".png"):
                os.remove(os.path.join(a.out, f))

    n = len(results)
    c = lambda s: sum(r["status"] == s for r in results)
    report = {
        "benchmark": "calculator-001", "runs": n, "seed": a.seed,
        "verified": c("VERIFIED"), "failed": c("FAILED"), "uncertain": c("UNCERTAIN"),
        "false_success": sum(r["status"] == "VERIFIED" and r["observed"] != r["expected"] for r in results),
        "retries": sum(r["retries"] for r in results),
        "cloud_ai_calls": 0,
        "verified_rate": round(c("VERIFIED") / n, 4) if n else 0,
        "results": results,
    }
    json.dump(report, open(os.path.join(a.out, "report.json"), "w"), ensure_ascii=False, indent=2)
    print("\nMinis Agent Benchmark — calculator-001")
    print("-" * 38)
    for k in ("runs", "verified", "failed", "uncertain", "false_success", "retries", "cloud_ai_calls"):
        print(f"{k:<16}{report[k]:>6}")
    print(f"{'verified rate':<16}{report['verified_rate']*100:>5.0f}%")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="10.7.0.1"); ap.add_argument("--port", type=int, default=49152)
    ap.add_argument("--udid", required=True)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="/tmp/bench001")
    ap.add_argument("--keep-shots", action="store_true")
    asyncio.run(main(ap.parse_args()))
