#!/usr/bin/env python3
"""Writes status.json. Each source is isolated so one failure never blocks the others.
Currently: the Met Water Supply Conditions Report (parsed from its PDF), generated timestamp, manual values from config/manual.json, and carry-forward
of the last deployed status.json. Reservoir, snowpack and ISS sources are not yet built."""
import argparse, json, datetime, os, re, subprocess, urllib.request

REPORT_URL = "https://www.bewaterwise.com/water_supply_conditions/water_supply_conditions.pdf"

def load_previous(site_url):
    if not site_url:
        return {}
    try:
        with urllib.request.urlopen(site_url.rstrip("/") + "/status.json", timeout=20) as r:
            return json.load(r)
    except Exception as e:
        print("no previous status.json:", e)
        return {}

def parse_report(text, layout=None):
    """Pull the headline numbers out of pdftotext output of Met's one-page Water Supply Conditions Report."""
    def nums(pat):
        return re.findall(pat, text)
    def one(pat):
        m = re.search(pat, text)
        return m.group(1) if m else None
    # the layout-preserving text keeps left-to-right order: Northern Sierra first, Upper Colorado second
    lt = layout if layout is not None else text
    rain = re.findall(r"Cumulative rain: ([\d.]+) inches", lt)
    snow = re.findall(r"Current snow water equivalent ([\d.]+) inches", lt)
    feet = [float(x.replace(",", "")) for x in nums(r"([\d,]+\.\d+) feet")]
    r = {
        "as_of": one(r"As of: ([A-Za-z]+ \d+, \d{4})"),
        "sierra_rain_in": float(rain[0]) if len(rain) > 0 else None,
        "uc_rain_in": float(rain[1]) if len(rain) > 1 else None,
        "sierra_swe_in": float(snow[0]) if len(snow) > 0 else None,
        "uc_swe_in": float(snow[1]) if len(snow) > 1 else None,
        "oroville_maf": one(r"Lake Oroville\s+([\d.]+) MAF"),
        "powell_maf": one(r"Lake Powell\s+([\d.]+) MAF"),
        "mead_maf": one(r"Lake Mead\s+([\d.]+) MAF"),
        "swp_san_luis_taf": one(r"SWP San Luis\s+(\d+) TAF"),
        "san_luis_total_maf": one(r"Total San Luis\s+([\d.]+) MAF"),
        "powell_ft": max(feet) if feet else None,
        "mead_ft": min(feet) if feet else None,
        "powell_inflow_pct": one(r"water year (\d+) ?%"),
    }
    for k in ("oroville_maf", "powell_maf", "mead_maf", "swp_san_luis_taf", "san_luis_total_maf", "powell_inflow_pct"):
        if r[k] is not None:
            r[k] = float(r[k])
    if r["as_of"]:
        r["as_of"] = datetime.datetime.strptime(r["as_of"], "%B %d, %Y").strftime("%Y-%m-%d")
    return r

def fetch_report(cache):
    os.makedirs(cache, exist_ok=True)
    pdf = os.path.join(cache, "wscr.pdf")
    req = urllib.request.Request(REPORT_URL, headers={"User-Agent": "horizon-board-pipeline"})
    with urllib.request.urlopen(req, timeout=30) as r, open(pdf, "wb") as f:
        f.write(r.read())
    text = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout
    layout = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout
    # picture of the whole report for the board, cropped to the content area
    out_png = os.path.join(cache, "water_supply")
    subprocess.run(["pdftocairo", "-png", "-r", "150", "-singlefile", "-x", "85", "-y", "45", "-W", "1980", "-H", "1190", pdf, out_png], check=True)
    rep = parse_report(text, layout)
    # a parse that lost most fields is treated as a failure so the last good report is carried forward
    if sum(1 for v in rep.values() if v is not None) < 10:
        raise ValueError("report parse incomplete: %r" % rep)
    return rep

def copy_image(cache, out):
    src = os.path.join(cache, "water_supply.png")
    if os.path.exists(src):
        d = os.path.join(os.path.dirname(os.path.abspath(out)), "water_supply.png")
        with open(src, "rb") as f, open(d, "wb") as g:
            g.write(f.read())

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
    try:
        out["wscr"] = {"fetched": now, "source": REPORT_URL, **fetch_report(a.cache)}
        copy_image(a.cache, a.out)
    except Exception as e:
        print("water report failed, carrying forward:", e)
        if prev.get("wscr"):
            out["wscr"] = prev["wscr"]
        else:
            try:
                with open("config/water_seed.json") as f:
                    out["wscr"] = json.load(f)
            except Exception as e2:
                print("no seed either:", e2)
    for key in ("agendas", "iss"):
        if key in prev:
            out[key] = prev[key]
    with open(a.out, "w") as f:
        json.dump(out, f, indent=2)

if __name__ == "__main__":
    main()
