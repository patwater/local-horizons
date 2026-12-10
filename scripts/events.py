#!/usr/bin/env python3
"""Upcoming board meetings (CVWD, FMWD, Met) with a short summary of the latest posted agenda, plus hand-entered events.

Everything here is public information fetched without credentials. Each organisation is isolated so one failure never
blocks the others. PDFs are read with pdftotext (poppler)."""
import datetime, json, os, re, subprocess, urllib.request, urllib.parse
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Los_Angeles")
UA = {"User-Agent": "horizon-board-pipeline"}

CVWD_MEDIA = "https://www.cvwd.com/wp-json/wp/v2/media?search=agenda&per_page=12&orderby=date&order=desc&_fields=date,source_url,mime_type"
CVWD_PAGE = "https://www.cvwd.com/about-us/governance/board-meetings-agendas/"
FMWD_HOME = "https://www.fmwd.com/home"
FMWD_PAGE = "https://www.fmwd.com/board-agenda-packet"
MET_EVENTS = "https://webapi.legistar.com/v1/mwdh2o/events?$filter=%s&$orderby=EventDate"
MET_PAGE = "https://mwdh2o.legistar.com/Calendar.aspx"


def _get(url, binary=False, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", "replace")


def pdf_text(url, cache, pages=4):
    os.makedirs(cache, exist_ok=True)
    name = re.sub(r"\W+", "_", url)[-80:] + ".pdf"
    path = os.path.join(cache, name)
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(_get(url, binary=True, timeout=90))
    return subprocess.run(["pdftotext", "-layout", "-f", "1", "-l", str(pages), path, "-"], capture_output=True, text=True, check=True).stdout


# ---------- date rules ----------
def nth_weekday(year, month, weekday, n):
    d = datetime.date(year, month, 1)
    d += datetime.timedelta(days=(weekday - d.weekday()) % 7)
    return d + datetime.timedelta(weeks=n - 1)


def next_by_rule(today, weekday, nths, count=2):
    out, y, m = [], today.year, today.month
    for _ in range(14):
        for n in nths:
            d = nth_weekday(y, m, weekday, n)
            if d >= today:
                out.append(d)
        m += 1
        if m > 12:
            m, y = 1, y + 1
        if len(out) >= count:
            break
    return sorted(out)[:count]


# ---------- agenda parsing ----------
ROUTINE = re.compile(r"(minutes|disbursements|financial statements|treasurer|call to order|pledge|roll call|quorum|public comment|adjourn|report on directors|chair.s (monthly )?(activity )?report|general (manager|counsel|auditor).s|ethics officer.s|summary of activities|recognition of|draft committee and board|written communications|oath of office|adoption of agenda|translated agendas|attachments)", re.I)
PREFIX = re.compile(r"^(discussion and action|consideration and (motion|action)( to)?|consideration of|action|discussion regarding|discussion)\s+(to\s+)?((approving|approve|adopting|adopt|reaffirming|allocating|authorizing|authorize)\b)?\s*", re.I)


def short(title, limit=78):
    t = re.sub(r"\s+", " ", title).strip()
    t = re.split(r"\s[–—-]\s(?=[A-Z])", t)[0] if re.match(r"^[A-Za-z0-9 ,&'/()]{8,60}\s[–—]\s", t) else t
    t = re.split(r"\.\s+(?=[A-Z])", t)[0]
    t2 = PREFIX.sub("", t).strip()
    t = t2 or t
    t = t[:1].upper() + t[1:]
    if len(t) > limit:
        t = t[: limit - 1].rsplit(" ", 1)[0] + "…"
    return t.rstrip(".")


def numbered_items(text):
    """CVWD and FMWD style: numbered items under an 'Action Calendar' or 'Action Items' heading."""
    lines = text.splitlines()
    items, cur, in_action, consent = [], None, False, 0
    in_consent = False
    head = re.compile(r"^\s*(?:\d+\.\s+)?([A-Z][A-Za-z &/]+?)\s*$")
    item = re.compile(r"^\s{2,}(\d+(?:\.\d+)?)\.?\s+(\S.*)$")
    for ln in lines:
        if re.match(r"^\s*(Foothill|Crescenta Valley|Regular Meeting|Regular Board)", ln) and "Page" in ln:
            continue
        h = head.match(ln)
        if h and not item.match(ln):
            name = h.group(1).strip().lower()
            if re.match(r"(action calendar|action items?)$", name):
                in_action, in_consent = True, False
                cur = None
                continue
            if re.match(r"consent (calendar|items?)$", name):
                in_action, in_consent = False, True
                cur = None
                continue
            if name in ("information items", "information item", "closed session", "general manager's report", "staff and committee reports", "other business") or re.match(r"(directors.? oral reports|public comments?|preliminary matters|call to order.*)$", name):
                in_action, in_consent = False, False
                cur = None
                continue
        m = item.match(ln)
        if m and (in_action or in_consent):
            if in_consent:
                consent += 1
                cur = None
                continue
            cur = [m.group(2).strip()]
            items.append(cur)
            continue
        if cur is not None and ln.strip() and re.match(r"^\s{4,}\S", ln) and not item.match(ln):
            cur.append(ln.strip())
        elif not ln.strip():
            pass
        elif cur is not None and not re.match(r"^\s{4,}", ln):
            cur = None
    return [short(" ".join(i)) for i in items], consent


def lettered_items(text):
    """Met / Legistar style: lettered or numbered items whose line ends with a file number such as 21-6417."""
    lines = text.splitlines()
    out, i = [], 0
    start = re.compile(r"^\s+(?:[A-Z]|\d+)\.\s+(.*?)\s{2,}(\d{2}-\d{3,5})\s*$")
    while i < len(lines):
        m = start.match(lines[i])
        if m:
            parts = [m.group(1).strip()]
            j = i + 1
            while j < len(lines) and lines[j].strip() and not lines[j].strip().startswith("Attachments") and not start.match(lines[j]) and not re.match(r"^\s+[A-Z]\.\s", lines[j]):
                parts.append(lines[j].strip())
                j += 1
            out.append(" ".join(parts))
            i = j
        else:
            i += 1
    return [short(t) for t in out if not ROUTINE.search(t)]


def agenda_summary(items, n=5):
    seen, res = set(), []
    for t in items:
        k = t.lower()[:40]
        if k in seen or ROUTINE.search(t):
            continue
        seen.add(k)
        res.append(t)
    return res[:n], max(0, len(res) - n)


# ---------- organisations ----------
def parse_long_date(s):
    m = re.search(r"([A-Z][a-z]+)\s+(\d{1,2}),\s+(\d{4})", s)
    if not m:
        return None
    try:
        return datetime.datetime.strptime("%s %s %s" % m.groups(), "%B %d %Y").date()
    except ValueError:
        return None


def cvwd(today, cache):
    nxt = next_by_rule(today, 1, [2, 4], 2)  # Tuesday = 1
    row = {"org": "CVWD", "name": "Crescenta Valley Water District board", "page": CVWD_PAGE,
           "next": [{"date": d.isoformat(), "time": "7:00 PM", "basis": "2nd and 4th Tuesday"} for d in nxt]}
    best = None
    try:
        media = json.loads(_get(CVWD_MEDIA))
        for m in media:
            if m.get("mime_type") != "application/pdf":
                continue
            txt = pdf_text(m["source_url"], cache, pages=3)
            if not re.search(r"Meeting of the Board of Directors", txt):
                continue
            dm = re.search(r"to be held on\s+\w+,\s+([A-Z][a-z]+ \d{1,2}, \d{4})", txt)
            d = parse_long_date(dm.group(1)) if dm else None
            if d and (best is None or d > best["date"]):
                items, consent = numbered_items(txt)
                best = {"date": d, "url": m["source_url"], "items": items, "consent": consent}
    except Exception as e:
        row["error"] = "agenda lookup failed: %s" % e
    if best:
        s, more = agenda_summary(best["items"])
        row["agenda"] = {"date": best["date"].isoformat(), "url": best["url"], "items": s, "more": more, "consent": best["consent"], "upcoming": best["date"] >= today}
    return row


def fmwd(today, cache):
    nxt = []
    for d in next_by_rule(today, 0, [4], 2):
        nxt.append({"date": d.isoformat(), "time": "4:00 PM", "basis": "4th Monday"})
    row = {"org": "FMWD", "name": "Foothill Municipal Water District board", "page": FMWD_PAGE, "next": nxt}
    try:
        html = _get(FMWD_HOME)
        links = re.findall(r'href="(/uploads/files/Board-Packets/[^"]+\.pdf)"', html)
        best = None
        for l in links[:3]:
            url = "https://www.fmwd.com" + urllib.parse.quote(urllib.parse.unquote(l), safe="/")
            txt = pdf_text(url, cache, pages=4)
            if "AGENDA" not in txt[:600].upper():
                continue
            d = parse_long_date(txt[:900])
            if d and (best is None or d > best["date"]):
                items, consent = numbered_items(txt)
                best = {"date": d, "url": url, "items": items, "consent": consent}
        if best:
            s, more = agenda_summary(best["items"])
            row["agenda"] = {"date": best["date"].isoformat(), "url": best["url"], "items": s, "more": more, "consent": best["consent"], "upcoming": best["date"] >= today}
    except Exception as e:
        row["error"] = "agenda lookup failed: %s" % e
    return row


COMMITTEE = {"Engineering": "Engineering", "Legislation": "Legislation", "Joint One Water": "One Water", "Legal": "Legal", "Audit": "Audit", "Organization": "Personnel", "Finance": "Finance"}


def met(today, cache):
    row = {"org": "Met", "name": "Metropolitan Water District board", "page": MET_PAGE, "next": []}
    lo = (today - datetime.timedelta(days=7)).isoformat()
    hi = (today + datetime.timedelta(days=75)).isoformat()
    flt = urllib.parse.quote("EventDate ge datetime'%s' and EventDate le datetime'%s'" % (lo, hi), safe="")
    events = json.loads(_get(MET_EVENTS % flt))
    boards = [e for e in events if re.search(r"Board of Directors", e.get("EventBodyName", "")) and e["EventDate"][:10] >= today.isoformat()]
    for e in boards[:2]:
        row["next"].append({"date": e["EventDate"][:10], "time": e.get("EventTime", ""), "basis": e.get("EventBodyName", "Board of Directors"),
                            "posted": bool(e.get("EventAgendaFile")), "url": e.get("EventAgendaFile") or ""})
    # items from the agendas of the most recent meeting week (committees do most of the substantive work)
    recent = [e for e in events if e["EventDate"][:10] < today.isoformat() and e.get("EventAgendaFile")]
    if recent:
        last_day = max(e["EventDate"][:10] for e in recent)
        wk = [e for e in recent if (datetime.date.fromisoformat(last_day) - datetime.date.fromisoformat(e["EventDate"][:10])).days <= 3]
        collected, first_url = [], None
        for e in wk:
            try:
                txt = pdf_text(e["EventAgendaFile"], cache, pages=8)
            except Exception:
                continue
            label = next((v for k, v in COMMITTEE.items() if e["EventBodyName"].startswith(k)), "")
            if not label:
                label = "Board" if "Board" in e["EventBodyName"] else e["EventBodyName"].split()[0]
            for m in re.finditer(r"^\s*(\d{1,2}-\d{1,2})\s+(.+?)\s+\d{2}-\d{3,5}\s*$", txt, re.M):
                collected.append("%s: %s" % (label, short(m.group(2))))
            first_url = first_url or e["EventAgendaFile"]
        s, more = agenda_summary(collected, 5)
        row["agenda"] = {"date": last_day, "url": first_url or "", "items": s, "more": more, "consent": 0, "upcoming": False}
    return row


def manual(today, path):
    try:
        with open(path) as f:
            data = json.load(f)
    except Exception:
        return []
    out = []
    for e in data.get("events", []):
        if e.get("date") and e["date"] >= today.isoformat():
            out.append({k: e.get(k, "") for k in ("org", "title", "date", "time", "where", "url")})
    return sorted(out, key=lambda x: x["date"])


def build(cache, manual_path="config/events.json"):
    today = datetime.datetime.now(TZ).date()
    orgs, errors = [], []
    for fn in (cvwd, fmwd, met):
        try:
            orgs.append(fn(today, cache))
        except Exception as e:
            errors.append("%s: %s" % (fn.__name__, e))
            print("events:", fn.__name__, "failed:", e)
    if not orgs:
        raise ValueError("no meetings built: %s" % errors)
    return {"today": today.isoformat(), "orgs": orgs, "manual": manual(today, manual_path),
            "civitas": {"name": "Civitas Pasadena", "url": "https://civitas.wildapricot.org/", "note": "calendar is members-only"}}


if __name__ == "__main__":
    import sys
    print(json.dumps(build(sys.argv[1] if len(sys.argv) > 1 else ".cache"), indent=1))
