#!/usr/bin/env python3
"""Writes status.json. Each source is isolated so one failure never blocks the others.
Currently: the Met Water Supply Conditions Report (parsed from its PDF), generated timestamp, manual values from config/manual.json, and carry-forward
of the last deployed status.json. Reservoir, snowpack and ISS sources are not yet built."""
import argparse, json, datetime, os, re, subprocess, urllib.request

CAISO = "https://www.caiso.com/outlook/current/"
EIA_GAS = "https://ir.eia.gov/ngs/wngsr.json"
EIA_CA_FUEL = "https://www.eia.gov/dnav/pet/pet_pri_gnd_dcus_sca_w.htm"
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

def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "horizon-board-pipeline"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def _csv(text):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    head = lines[0].split(",")
    return head, [l.split(",") for l in lines[1:]]

def _num(x):
    try:
        return float(x)
    except Exception:
        return None

def fetch_grid():
    """CAISO Today's Outlook: current stats plus today's 15-minute supply and demand curves (Pacific time)."""
    st = json.loads(_get(CAISO + "stats.txt"))
    status = st.get("gridstatus") or ["Normal"]
    out = {
        "slot": st.get("slotDate"),
        "status": ", ".join(status) if isinstance(status, list) else str(status),
        "renewables_pct": st.get("renewablesPercent"),
        "batteries_mw": st.get("currentBatteries"),
        "demand_mw": st.get("CurrentSystemDemand"),
        "solar_mw": st.get("currentSolar"),
        "reserve_mw": st.get("Current_reserve"),
        "required_reserve_mw": st.get("Required_reserve"),
        "peak_today_mw": st.get("TodaysPeakDemand"),
        "forecast_peak_mw": st.get("todayForecastPeakDemand"),
    }
    n = 96
    cols = {k: [None] * n for k in ("solar", "wind", "clean_other", "nuclear", "gas", "imports", "batteries", "demand", "demand_fc")}
    head, rows = _csv(_get(CAISO + "fuelsource.csv"))
    ix = {h: i for i, h in enumerate(head)}
    for r in rows:
        hh, mm = r[0].split(":")
        m = int(hh) * 60 + int(mm)
        if m % 15 or m // 15 >= n:
            continue
        i = m // 15
        g = lambda name: _num(r[ix[name]]) if name in ix and ix[name] < len(r) else None
        v = lambda name: g(name) or 0
        cols["solar"][i] = g("Solar")
        cols["wind"][i] = g("Wind")
        cols["clean_other"][i] = v("Geothermal") + v("Biomass") + v("Biogas") + v("Small hydro") + v("Large Hydro")
        cols["nuclear"][i] = g("Nuclear")
        cols["gas"][i] = v("Natural Gas") + v("Coal") + v("Other")
        cols["imports"][i] = g("Imports")
        cols["batteries"][i] = g("Batteries")
    head, rows = _csv(_get(CAISO + "demand.csv"))
    ix = {h: i for i, h in enumerate(head)}
    for r in rows:
        hh, mm = r[0].split(":")
        m = int(hh) * 60 + int(mm)
        if m % 15 or m // 15 >= n:
            continue
        i = m // 15
        if "Current demand" in ix and ix["Current demand"] < len(r):
            cols["demand"][i] = _num(r[ix["Current demand"]])
        if "Day ahead forecast" in ix and ix["Day ahead forecast"] < len(r):
            cols["demand_fc"][i] = _num(r[ix["Day ahead forecast"]])
    out["series"] = dict(step=15, **cols)
    if out["renewables_pct"] is None or sum(1 for x in cols["solar"] if x is not None) < 8:
        raise ValueError("grid parse incomplete")
    return out

def fetch_gas():
    """EIA Weekly Natural Gas Storage Report (released Thursdays). Pacific region = CA, OR, WA."""
    d = json.loads(_get(EIA_GAS).lstrip("\ufeff"))
    def region(name):
        for s in d["series"]:
            if s["name"].startswith(name):
                data = s["data"]; c = s["calculated"]
                return {"bcf": data[0][1], "week_ago": data[1][1], "year_ago": data[2][1], "avg5": c.get("5yr-avg"),
                        "net": c.get("net_change"), "pct_yoy": c.get("pct-change_yrago"), "pct_avg5": c.get("pct-chg_5yr-avg")}
        raise ValueError("region missing: " + name)
    rel = datetime.datetime.strptime(d["release_date"][:11], "%Y-%b-%d").strftime("%Y-%m-%d")
    return {"release": rel, "week": d["current_week"], "pacific": region("pacific"), "lower48": region("total lower 48")}

def fetch_fuel():
    """EIA weekly California retail gasoline and diesel prices (dollars per gallon)."""
    h = _get(EIA_CA_FUEL)
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).replace("&nbsp;", " ")
    weeks = re.findall(r"(\d\d/\d\d/\d\d)", text.split("View History")[0])[-6:]
    def row(label):
        m = re.search(re.escape(label) + r" ((?:\d+\.\d+ ){6})", text)
        if not m:
            raise ValueError("fuel row missing: " + label)
        return [float(x) for x in m.group(1).split()]
    out = {"weeks": weeks, "gasoline_all": row("Gasoline - All Grades"), "regular": row("Regular"), "diesel": row("Diesel (On-Highway) - All Types")}
    if len(weeks) != 6:
        raise ValueError("fuel weeks missing")
    return out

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
    try:
        out["grid"] = {"fetched": now, "source": CAISO, **fetch_grid()}
    except Exception as e:
        print("grid failed, carrying forward:", e)
        if prev.get("grid"):
            out["grid"] = prev["grid"]
    for key, fn, src in (("gas", fetch_gas, EIA_GAS), ("fuel", fetch_fuel, EIA_CA_FUEL)):
        try:
            out[key] = {"fetched": now, "source": src, **fn()}
        except Exception as e:
            print(key, "failed, carrying forward:", e)
            if prev.get(key):
                out[key] = prev[key]
    try:
        with open("config/ships.json") as f:
            sh = json.load(f)
        if sh.get("as_of"):
            out["ships"] = sh
    except Exception as e:
        print("ships.json skipped:", e)
    for key in ("agendas", "iss"):
        if key in prev:
            out[key] = prev[key]
    with open(a.out, "w") as f:
        json.dump(out, f, indent=2)

if __name__ == "__main__":
    main()
