#!/usr/bin/env python3
"""Protouch picks, double ranks and ticket card.

    python3 protouch.py week.json --out card.png [--games games.csv]

The run researches lines, injuries and weather; this script only applies the
Playbook's rules (Part C, approved through Dec 10, 2026) to them.
If the Playbook changes, change this file and its tests with it.
"""
import argparse, csv, heapq, json, math, statistics, sys, urllib.request
from datetime import datetime

GAMES_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
SEASONS = range(2015, 2026)
BANDWIDTH, WINDOW, SMOOTH = 1.5, 4.5, 0.5


# ---------- data ----------
def load_history(path=None):
    if path:
        text = open(path, encoding="utf-8").read()
    else:
        text = urllib.request.urlopen(GAMES_URL, timeout=60).read().decode("utf-8")
    out = []
    for g in csv.DictReader(text.splitlines()):
        if int(g["season"]) not in SEASONS or not g["spread_line"] or not g["result"]:
            continue
        r = float(g["result"])
        bucket = "D" if g["overtime"] == "1" or abs(r) < 7 else ("L" if r > 0 else "V")
        out.append((float(g["spread_line"]), bucket))  # spread > 0 = home favored
    if len(out) < 2000:
        sys.exit(f"history looks incomplete: only {len(out)} games")
    return out


def probabilities(history, home_spread):
    """Empirical L/D/V (Playbook C3). home_spread > 0 = home favored."""
    w = {"L": 0.0, "D": 0.0, "V": 0.0}
    n = 0
    for s, bucket in history:
        d = s - home_spread
        if abs(d) <= WINDOW:
            n += 1
            w[bucket] += math.exp(-0.5 * (d / BANDWIDTH) ** 2)
    total = sum(w.values()) + 3 * SMOOTH
    return {k: (v + SMOOTH) / total for k, v in w.items()}, n


def normal_model(home_spread, total):
    """Shadow model. Needs the game total."""
    sd = 13.5 * math.sqrt(total / 45)
    cdf = lambda x: 0.5 * (1 + math.erf((x - home_spread) / (sd * math.sqrt(2))))
    return {"L": 1 - cdf(6.5), "D": cdf(6.5) - cdf(-6.5), "V": cdf(-6.5)}


# ---------- line value (Playbook C5) ----------
def signed(line, home, away):
    """{'fav': team or None, 'by': points} -> home spread, positive = home favored."""
    by = float(line["by"])
    if by < 0:
        sys.exit(f"{away} at {home}: 'by' must be positive; name the favorite in 'fav'")
    if by == 0:
        return 0.0
    if line.get("fav") not in (home, away):
        sys.exit(f"{away} at {home}: favorite {line.get('fav')!r} is not one of the teams")
    return by if line["fav"] == home else -by


def line_value(game):
    """Median of qualifying pages; with fewer than 2, the freshest page."""
    home, away, lines = game["home"], game["away"], game.get("lines") or []
    if not lines:
        return None, None, "NOT VERIFIED: no line"
    good = [l for l in lines if l.get("qualifies", True)]
    totals = [float(l["total"]) for l in (good or lines) if l.get("total") is not None]
    total = statistics.median(totals) if totals else None
    if len(good) >= 2:
        return statistics.median(signed(l, home, away) for l in good), total, ""
    if any("stamp" not in l for l in lines):
        sys.exit(f"{away} at {home}: fewer than 2 qualifying pages, so every page needs a 'stamp'")
    freshest = max(lines, key=lambda l: datetime.fromisoformat(l["stamp"]))
    total = float(freshest["total"]) if freshest.get("total") is not None else total
    return signed(freshest, home, away), total, "fewer than 2 qualifying pages: used the freshest"


# ---------- rules ----------
def evaluate(game, history):
    home, away = game["home"], game["away"]
    spread, total, note = line_value(game)
    row = {"home": home, "away": away, "day": game.get("day", ""), "note": note,
           "kickoff": game.get("kickoff", ""), "spread": spread, "total": total}
    if spread is None:
        row.update(pick=None, pair=None, probs=None, conf=None, inicial=None)
        return row
    probs, n = probabilities(history, spread)
    fav = "L" if spread >= 0 else "V"          # pick'em counts as home
    order = sorted("LDV", key=lambda k: -probs[k])
    pick = order[0]
    if game.get("override"):                    # a stated reason is required
        o = game["override"]
        if o.get("pick") not in ("L", "D", "V") or not o.get("reason"):
            sys.exit(f"{away} at {home}: an override needs 'pick' (L/D/V) and 'reason'")
        pick = o["pick"]
        row["note"] = f"override: {o['reason']}"
    pair = (pick, next(k for k in order if k != pick))

    weather = game.get("weather") or {}
    if total is not None and total <= 45 and (weather.get("wind_mph", 0) >= 15 or weather.get("rain_pct", 0) >= 60):
        row["note"] = (row["note"] + "; " if row["note"] else "") + "weather flag: D co-primary"
        if pick != "D":
            pair = (pick, "D")

    row.update(pick=pick, pair=pair, probs=probs, n=n, conf=probs[pick],
               normal=normal_model(spread, total) if total else None,
               gain=probs[pair[1]] / probs[pair[0]],
               inicial=("LOCAL" if spread >= 0 else "VISITA") + " 1°")
    return row


def rank_key(r):
    """Playbook C4: highest second/first goes first. Ties keep input order."""
    return (1, 0) if r["spread"] is None else (0, -r["gain"])


def extra_singles(rows, count):
    """The most likely full results that the doubled ticket does not cover."""
    covered = [set(r["pair"]) if r["doubled"] else {r["pick"]} for r in rows]
    options = [sorted(r["probs"].items(), key=lambda kv: -kv[1]) for r in rows]
    value = lambda ix: math.prod(options[i][j][1] for i, j in enumerate(ix))
    start = (0,) * len(rows)
    heap, seen, out = [(-value(start), start)], {start}, []
    while heap and len(out) < count:
        v, ix = heapq.heappop(heap)
        line = [options[i][j][0] for i, j in enumerate(ix)]
        if not all(k in c for k, c in zip(line, covered)):
            out.append(line)
        for i in range(len(rows)):
            if ix[i] < 2:
                nxt = ix[:i] + (ix[i] + 1,) + ix[i + 1:]
                if nxt not in seen:
                    seen.add(nxt)
                    heapq.heappush(heap, (-value(nxt), nxt))
    return out


def build(week, history):
    rows = [evaluate(g, history) for g in week["games"]]
    for i, r in enumerate(sorted(rows, key=rank_key), 1):   # stable: ties keep input order
        r["rank"] = i if r["spread"] is not None else None
    return rows


def ticket_rows(week, rows):
    """13 flyer games in printed order, doubles on the best-ranked."""
    flyer = week["flyer"]
    by_match = {(r["home"], r["away"]): r for r in rows}
    out = []
    for m in flyer["games"]:
        key = (m["home"], m["away"])
        if key not in by_match:
            sys.exit(f"flyer game {m['away']} at {m['home']} is not in the games list (check home/away)")
        out.append(dict(by_match[key]))
    if len(out) != 13 or len({(r['home'], r['away']) for r in out}) != 13:
        sys.exit(f"a flyer has 13 different games, got {len(out)}")
    if any(r["spread"] is None for r in out):
        sys.exit("a flyer game has no verified line; the ticket cannot be built")
    doubles = int(flyer.get("doubles", week.get("doubles", 3)))
    ranked = sorted(out, key=lambda r: r["rank"])
    chosen = {id(r) for r in ranked[:doubles]}
    for r in out:
        r["doubled"] = id(r) in chosen
    return out, min(doubles, len(ranked)), extra_singles(out, int(week.get("singles", 0)))


def markdown(rows):
    head = ["| Game (home first) | Day | Line | L / D / V (est.) | Pick | Pair | Rank | Inicial | Note |",
            "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["spread"] is None:
            head.append(f"| {r['home']} - {r['away']} | {r['day']} | — | — | — | — | — | — | {r['note']} |")
            continue
        s = r["spread"]
        line = "PK" if s == 0 else f"{r['home'] if s > 0 else r['away']} -{abs(s):g}"
        p = r["probs"]
        head.append(
            f"| {r['home']} - {r['away']} | {r['day']} | {line} | "
            f"{p['L']:.0%} / {p['D']:.0%} / {p['V']:.0%} | {r['pick']} | "
            f"{'/'.join(r['pair']) if r['pair'] else 'single'} | {r['rank']} | {r['inicial']} | {r['note']} |")
    return "\n".join(head)


# ---------- card ----------
def draw_card(week, rows, path, ticket=None):
    from PIL import Image, ImageDraw, ImageFont

    def font(size, bold=False):
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        for p in (f"/usr/share/fonts/truetype/dejavu/{name}", name):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
        return ImageFont.load_default(size)

    INK, MUTED, BG, STRIPE = (20, 24, 33), (100, 108, 122), (255, 255, 255), (243, 245, 248)
    PICK, SECOND, TAG = (14, 92, 70), (196, 232, 218), (180, 83, 9)
    data = ticket[0] if ticket else rows
    doubles = int(week.get("doubles", 3))
    singles = int(week.get("singles", 0))
    W, RH, TOP = 1080, 84, 200
    H = TOP + RH * len(data) + 320 + 48 * (singles + 1 if singles else 0)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    def text(x, y, s, size=26, bold=False, fill=INK, anchor="lm"):
        d.text((x, y), s, font=font(size, bold), fill=fill, anchor=anchor)

    text(36, 50, f"PROTOUCH {week.get('concurso', '')}", 44, True)
    kind = "BOLETO" if ticket else "TODOS LOS PARTIDOS"
    text(36, 100, f"{kind} · {week.get('label', '')}", 26, fill=MUTED)
    text(36, 134, week.get("status", ""), 24, True, TAG)
    cols = {"L": 600, "D": 686, "V": 772}
    for k, x in cols.items():
        text(x, 175, k, 28, True, anchor="mm")
    text(868, 175, "Prob.", 22, True, MUTED, "mm")
    text(950, 175, "#" if ticket else "Rank", 22, True, MUTED, "mm")
    text(1028, 175, "Inicial", 22, True, MUTED, "mm")
    text(36, 175, "LOCAL - VISITA", 22, True, MUTED)

    for i, r in enumerate(data):
        y = TOP + i * RH
        if i % 2 == 0:
            d.rectangle([16, y, W - 16, y + RH - 1], fill=STRIPE)
        mid = y + RH // 2
        label, size = f"{r['home']} - {r['away']}", 30
        while d.textlength(label, font=font(size, True)) > 500 and size > 18:
            size -= 1
        text(36, mid - 14, label, size, True)
        sub = r["day"] + (f" {r['kickoff']}" if r["kickoff"] else "")
        if ticket and r.get("doubled"):
            sub += "  ·  DOBLE"
        text(36, mid + 22, sub, 21, fill=TAG if ticket and r.get("doubled") else MUTED)
        for k, x in cols.items():
            box = [x - 32, mid - 28, x + 32, mid + 28]
            primary = r["pick"] == k
            second = bool(r["pair"]) and k in r["pair"] and not primary
            if ticket:
                marked = primary or (second and r.get("doubled"))
                fill = PICK if marked else BG
                tcol = BG if marked else (190, 194, 202)
            else:
                fill = PICK if primary else SECOND if second else BG
                tcol = BG if primary else INK if second else (190, 194, 202)
            d.rounded_rectangle(box, 10, fill=fill, outline=PICK if fill != BG else (190, 194, 202), width=3)
            text(x, mid, k, 28, True, tcol, "mm")
        if r["spread"] is None:
            text(908, mid, "NOT VERIFIED", 20, True, TAG, "mm")
            continue
        text(868, mid, f"{r['conf']:.0%}", 25, fill=INK, anchor="mm")
        number = str(i + 1) if ticket else str(r["rank"])
        text(950, mid, number, 30, not ticket and r["rank"] <= doubles, anchor="mm")
        team, quarter = r["inicial"].split()
        text(1028, mid, f"{team[0]} {quarter}", 25, anchor="mm")

    y = TOP + RH * len(data) + 40
    if ticket:
        n = ticket[1]
        combos = 2 ** n
        text(36, y, f"{n} dobles = ${combos * 10} MXN" + (f" + {len(ticket[2])} sencillos = ${(combos + len(ticket[2])) * 10}" if ticket[2] else f" · {combos} combinaciones"), 32, True)
        g = week["flyer"].get("inicial_game")
        ini = next((r["inicial"] for r in data if g and r["home"] == g["home"] and r["away"] == g["away"]), None)
        text(36, y + 56, f"Inicial: {g['home']} - {g['away']} → {ini}" if ini
             else "Inicial: flyer's Inicial game not given", 32, True)
        text(36, y + 112, "Filled box = mark it on the ticket", 24, fill=MUTED)
        for i, line in enumerate(ticket[2]):
            text(36, y + 250 + 48 * i, f"Single {'ABCDEFGH'[i]} ($10): {' '.join(line)}", 28, True)
        if ticket[2]:
            text(36, y + 250 + 48 * len(ticket[2]), "In game order 1-13; same Inicial on every ticket", 22, fill=MUTED)
    else:
        text(36, y, f"Mark each flyer game's pick; double the {doubles} lowest ranks", 28, True)
        text(36, y + 48, "Inicial: use the row of the flyer's Inicial game (L = local, V = visita)", 24)
        text(36, y + 96, f"${10 * 2 ** doubles + 10 * singles} MXN = {doubles} doubles"
             + (f" + {singles} singles" if singles else f" = {2 ** doubles} combinations"), 28, True)
        text(36, y + 150, "Dark = pick · light = second box if that game is doubled", 22, fill=MUTED)
        for i in range(singles):
            n = doubles + 1 + i
            text(36, y + 250 + 48 * i, f"Single {'ABCDEFGH'[i]} ($10): flyer game ranked #{n} among flyer games goes light", 24, True)
    text(36, y + 200, "Prob. is an estimate · L/V need 7+ points · D = 1-6 or tie", 22, fill=MUTED)
    img.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("week")
    ap.add_argument("--out", default="card.png")
    ap.add_argument("--games", help="local nflverse games.csv (downloaded if omitted)")
    a = ap.parse_args()
    week = json.load(open(a.week, encoding="utf-8"))
    rows = build(week, load_history(a.games))
    draw_card(week, rows, a.out)
    print(markdown(rows))
    print(f"\ncard: {a.out}")
    if week.get("flyer"):
        path = a.out.rsplit(".", 1)[0] + "-ticket.png"
        ticket = ticket_rows(week, rows)
        draw_card(week, rows, path, ticket)
        for i, line in enumerate(ticket[2], 1):
            print(f"extra single {i}: {' '.join(line)}")
        print(f"ticket: {path}")


if __name__ == "__main__":
    main()
