#!/usr/bin/env python3
"""Writes status.json. Each source is isolated so one failure never blocks the others.
Currently: generated timestamp, manual values from config/manual.json, and carry-forward
of the last deployed status.json. Reservoir, snowpack and ISS sources are not yet built."""
import argparse, json, datetime, urllib.request

def load_previous(site_url):
    if not site_url:
        return {}
    try:
        with urllib.request.urlopen(site_url.rstrip("/") + "/status.json", timeout=20) as r:
            return json.load(r)
    except Exception as e:
        print("no previous status.json:", e)
        return {}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="status.json")
    ap.add_argument("--cache", default=".cache")
    ap.add_argument("--site-url", default="")
    a = ap.parse_args()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prev = load_previous(a.site_url)
    out = {"generated": now}
    water = dict(prev.get("water") or {})  # carry forward with original dates
    try:
        with open("config/manual.json") as f:
            for k, v in json.load(f).items():
                if isinstance(v, dict) and v.get("value") is not None:
                    water[k] = v
    except Exception as e:
        print("manual.json skipped:", e)
    if water:
        out["water"] = water
    for key in ("agendas", "iss"):
        if key in prev:
            out[key] = prev[key]
    with open(a.out, "w") as f:
        json.dump(out, f, indent=2)

if __name__ == "__main__":
    main()
