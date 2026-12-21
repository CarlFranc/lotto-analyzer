"""PCSO Lotto Analyzer - local web app.

Run:  python server.py   (then open the address it prints, usually http://127.0.0.1:8765)
The Excel workbook in this folder is the database. Every change is saved
straight into it, and a copy of the previous version goes into ./backups.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import threading
import webbrowser
from datetime import datetime, date
from copy import copy

from flask import Flask, jsonify, request, send_from_directory
from openpyxl import load_workbook

import analysis

BASE = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(BASE, "backups")
DEFAULT_NAME = "lotto results.xlsx"

GAMES = {
    "6-58": {"name": "Ultra Lotto 6/58", "max": 58, "days": "Tue, Fri, Sun"},
    "6-55": {"name": "Grand Lotto 6/55", "max": 55, "days": "Mon, Wed, Sat"},
    "6-49": {"name": "Super Lotto 6/49", "max": 49, "days": "Tue, Thu, Sun"},
    "6-45": {"name": "Mega Lotto 6/45", "max": 45, "days": "Mon, Wed, Fri"},
    "6-42": {"name": "Lotto 6/42", "max": 42, "days": "Tue, Thu, Sat"},
}
MIN_DRAWS = 10
HEADERS = ["LOTTO GAME", "COMBINATIONS", "DRAW DATE", "JACKPOT (PHP)", "WINNERS"]

app = Flask(__name__, static_folder=os.path.join(BASE, "static"), static_url_path="/static")
app.json.sort_keys = False
lock = threading.Lock()
_cache = {"mtime": None, "path": None, "data": None}


# --------------------------------------------------------------------------
# Excel "database"
# --------------------------------------------------------------------------
def db_path():
    files = [f for f in glob.glob(os.path.join(BASE, "*.xlsx"))
             if not os.path.basename(f).startswith("~$")]
    if not files:
        return None
    return max(files, key=os.path.getmtime)


def find_sheet(wb, key):
    digits = key.split("-")[1]
    for ws in wb.worksheets:
        if ws.title.strip() == key:
            return ws
    for ws in wb.worksheets:  # e.g. "Ultra Lotto 6-58", "6/58"
        if re.search(r"6\s*[-/ ]\s*" + digits + r"\b", ws.title):
            return ws
    for ws in wb.worksheets:  # look at game name column
        v = ws.cell(2, 1).value
        if v and re.search(r"6\s*/\s*" + digits + r"\b", str(v)):
            return ws
    return None


def parse_numbers(text):
    return [int(x) for x in re.findall(r"\d+", str(text or ""))]


def to_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):  # Excel serial
        return date.fromordinal(date(1899, 12, 30).toordinal() + int(v))
    if isinstance(v, str):
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y", "%m-%d-%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                pass
    return None


def read_workbook(path):
    wb = load_workbook(path, data_only=True)
    out, problems = {}, []
    for key, g in GAMES.items():
        ws = find_sheet(wb, key)
        rows = []
        if ws is None:
            problems.append(f"No sheet found for {g['name']}")
            out[key] = rows
            continue
        for r, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not row or all(v in (None, "") for v in row):
                continue
            nums = parse_numbers(row[1] if len(row) > 1 else None)
            d = to_date(row[2] if len(row) > 2 else None)
            if len(nums) != 6 or len(set(nums)) != 6 or not all(1 <= n <= g["max"] for n in nums) or not d:
                problems.append(f"{ws.title} row {r}: skipped (could not read numbers/date)")
                continue
            jackpot = row[3] if len(row) > 3 else None
            winners = row[4] if len(row) > 4 else None
            rows.append({
                "row": r, "date": d.isoformat(), "numbers": nums,
                "jackpot": float(jackpot) if isinstance(jackpot, (int, float)) else None,
                "winners": int(winners) if isinstance(winners, (int, float)) else None,
            })
        rows.sort(key=lambda x: (x["date"], x["row"]))
        out[key] = rows
    return out, problems


def load_data(force=False):
    path = db_path()
    if not path:
        return None, [], None
    m = os.path.getmtime(path)
    if force or _cache["data"] is None or _cache["mtime"] != m or _cache["path"] != path:
        data, problems = read_workbook(path)
        _cache.update(mtime=m, path=path, data=(data, problems), stats={})
    data, problems = _cache["data"]
    return data, problems, path


def backup(path):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H%M%S-%f")[:-3]
    name = os.path.splitext(os.path.basename(path))[0]
    shutil.copy2(path, os.path.join(BACKUP_DIR, f"{name} ({stamp}).xlsx"))
    # keep the 30 most recent backups
    olds = sorted((f for f in glob.glob(os.path.join(BACKUP_DIR, "*.xlsx")) if "_upload_in_progress" not in f),
                  key=os.path.getmtime)
    for f in olds[:-30]:
        os.remove(f)


def save_wb(wb, path):
    try:
        wb.save(path)
    except PermissionError:
        raise RuntimeError("The Excel file is open in another program. Close it in Excel and try again.")


def stats_for(key):
    data, _, _ = load_data()
    cache = _cache.setdefault("stats", {})
    if key not in cache:
        cache[key] = analysis.analyze(data[key], GAMES[key]["max"])
    return cache[key]


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/summary")
def summary():
    data, problems, path = load_data()
    if data is None:
        return jsonify({"file": None, "games": GAMES, "min_draws": MIN_DRAWS})
    games = {}
    for k, g in GAMES.items():
        rows = data[k]
        games[k] = {**g, "draws": len(rows),
                    "last": rows[-1] if rows else None,
                    "first_date": rows[0]["date"] if rows else None}
    return jsonify({"file": os.path.basename(path), "games": games, "problems": problems[:50], "min_draws": MIN_DRAWS,
                    "modified": datetime.fromtimestamp(os.path.getmtime(path)).strftime("%b %d, %Y %I:%M %p")})


@app.get("/api/game/<key>")
def game(key):
    if key not in GAMES:
        return jsonify({"error": "Unknown game"}), 404
    data, _, _ = load_data()
    if data is None:
        return jsonify({"error": "No Excel file loaded yet. Upload one first."}), 400
    rows = data[key]
    if len(rows) < MIN_DRAWS:
        return jsonify({"error": f"{GAMES[key]['name']} has {len(rows)} result(s) in the Excel file. "
                                 f"Add at least {MIN_DRAWS} (sheet \"{key}\") to see the analysis.",
                        "not_enough": True, "game": GAMES[key]}), 400
    st = stats_for(key)
    return jsonify({"game": GAMES[key], "stats": st, "recent": rows[-40:][::-1]})


@app.get("/api/picks/<key>")
def picks(key):
    if key not in GAMES:
        return jsonify({"error": "Unknown game"}), 404
    data, _, _ = load_data()
    if not data or len(data[key]) < MIN_DRAWS:
        return jsonify({"error": f"Need at least {MIN_DRAWS} draws for this game."}), 400
    strategy = request.args.get("strategy", "pattern")
    if strategy not in analysis.STRATEGIES:
        strategy = "pattern"
    count = max(5, min(10, int(request.args.get("count", 5))))
    seed = int(request.args.get("seed", 0))
    result = analysis.generate(data[key], GAMES[key]["max"], strategy, count, seed, stats=stats_for(key))
    return jsonify({"strategy": strategy, "strategies": analysis.STRATEGIES, "picks": result})


@app.get("/api/backtest/<key>")
def backtest(key):
    if key not in GAMES:
        return jsonify({"error": "Unknown game"}), 404
    data, _, _ = load_data()
    if not data or len(data[key]) < 60:
        return jsonify({"error": "The reality check needs at least 60 draws for this game."}), 400
    strategy = request.args.get("strategy", "pattern")
    if strategy not in analysis.STRATEGIES:
        strategy = "pattern"
    bt = _cache.setdefault("bt", {})
    ck = (key, strategy, _cache["mtime"])
    if ck not in bt:
        bt[ck] = analysis.backtest(data[key], GAMES[key]["max"], strategy)
    return jsonify(bt[ck])


@app.get("/api/patterns/<key>")
def patterns(key):
    if key not in GAMES:
        return jsonify({"error": "Unknown game"}), 404
    data, _, _ = load_data()
    if not data or len(data[key]) < 60:
        return jsonify({"error": "The pattern finder needs at least 60 draws for this game."}), 400
    pc = _cache.setdefault("patterns", {})
    ck = (key, _cache["mtime"])
    if ck not in pc:
        pc[ck] = analysis.pattern_report(data[key], GAMES[key]["max"], stats=stats_for(key))
    return jsonify(pc[ck])


@app.post("/api/upload")
def upload():
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith((".xlsx", ".xlsm")):
        return jsonify({"error": "Please choose an .xlsx Excel file."}), 400
    os.makedirs(BACKUP_DIR, exist_ok=True)
    tmp = os.path.join(BACKUP_DIR, "_upload_in_progress.xlsx")
    f.save(tmp)
    try:
        data, problems = read_workbook(tmp)
    except Exception as e:  # noqa: BLE001
        os.remove(tmp)
        return jsonify({"error": f"Could not read that file: {e}"}), 400
    total = sum(len(v) for v in data.values())
    if total == 0:
        os.remove(tmp)
        return jsonify({"error": "No lotto results found in that file. Expected sheets 6-58, 6-55, 6-49, 6-45, 6-42."}), 400
    with lock:
        current = db_path()
        if current:
            backup(current)
            os.remove(current)
        name = os.path.basename(f.filename) or DEFAULT_NAME
        name = re.sub(r'[\\/:*?"<>|]', "_", name)
        if not name.lower().endswith(".xlsx"):
            name = os.path.splitext(name)[0] + ".xlsx"
        os.replace(tmp, os.path.join(BASE, name))
        load_data(force=True)
    return jsonify({"ok": True, "file": name, "draws": {k: len(v) for k, v in data.items()},
                    "problems": problems[:50]})


@app.post("/api/result")
def add_result():
    body = request.get_json(force=True) or {}
    key = body.get("game")
    if key not in GAMES:
        return jsonify({"error": "Choose a game."}), 400
    g = GAMES[key]
    nums = [int(n) for n in body.get("numbers", []) if str(n).strip() != ""]
    if len(nums) != 6:
        return jsonify({"error": "Enter all 6 numbers."}), 400
    if len(set(nums)) != 6:
        return jsonify({"error": "Numbers must all be different."}), 400
    if not all(1 <= n <= g["max"] for n in nums):
        return jsonify({"error": f"Numbers must be between 1 and {g['max']}."}), 400
    d = to_date(body.get("date", ""))
    if not d:
        return jsonify({"error": "Enter a valid draw date."}), 400
    jackpot = body.get("jackpot")
    winners = body.get("winners")
    try:
        jackpot = float(str(jackpot).replace(",", "").replace("₱", "")) if str(jackpot or "").strip() else None
        winners = int(winners) if str(winners if winners is not None else "").strip() else None
    except ValueError:
        return jsonify({"error": "Jackpot and winners must be numbers."}), 400

    with lock:
        data, _, path = load_data(force=True)
        if not path:
            return jsonify({"error": "No Excel file loaded yet. Upload one first."}), 400
        if any(r["date"] == d.isoformat() for r in data[key]) and not body.get("overwrite"):
            return jsonify({"error": f"{g['name']} already has a result on {d.isoformat()}.",
                            "duplicate": True}), 409
        wb = load_workbook(path)
        ws = find_sheet(wb, key)
        if ws is None:
            ws = wb.create_sheet(key)
            ws.append(HEADERS)
        game_label = ws.cell(2, 1).value or g["name"]

        target = None
        if body.get("overwrite"):
            for r in data[key]:
                if r["date"] == d.isoformat():
                    target = r["row"]
        if target is None:
            last = ws.max_row
            while last > 1 and all(ws.cell(last, c).value in (None, "") for c in range(1, 6)):
                last -= 1
            target = last + 1
            if last >= 2:  # copy the look of the row above
                for c in range(1, 6):
                    src, dst = ws.cell(last, c), ws.cell(target, c)
                    if src.has_style:
                        dst.font, dst.border, dst.fill = copy(src.font), copy(src.border), copy(src.fill)
                        dst.number_format, dst.alignment = src.number_format, copy(src.alignment)
                        dst.protection = copy(src.protection)
        ws.cell(target, 1).value = game_label
        ws.cell(target, 2).value = "-".join(f"{n:02d}" for n in nums)
        ws.cell(target, 3).value = datetime(d.year, d.month, d.day)
        if ws.cell(target, 3).number_format == "General":
            ws.cell(target, 3).number_format = "d-mmm-yyyy"
        ws.cell(target, 4).value = jackpot
        ws.cell(target, 5).value = winners
        backup(path)
        try:
            save_wb(wb, path)
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 423
        load_data(force=True)
    return jsonify({"ok": True, "row": target, "sheet": ws.title})


@app.delete("/api/result/<key>/<int:row>")
def delete_result(key, row):
    if key not in GAMES:
        return jsonify({"error": "Unknown game"}), 404
    with lock:
        data, _, path = load_data(force=True)
        match = [r for r in data[key] if r["row"] == row]
        if not match:
            return jsonify({"error": "That row was not found. Refresh and try again."}), 404
        wb = load_workbook(path)
        ws = find_sheet(wb, key)
        ws.delete_rows(row, 1)
        backup(path)
        try:
            save_wb(wb, path)
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 423
        load_data(force=True)
    return jsonify({"ok": True})


def find_port(start):
    """Use the first free port from `start` (macOS keeps 5000 busy for AirPlay)."""
    import socket
    for p in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return start


@app.after_request
def no_cache(resp):
    # Safari caches aggressively; always serve the latest page, script and data.
    resp.headers["Cache-Control"] = "no-store"
    return resp


if __name__ == "__main__":
    port = find_port(int(os.environ.get("PORT", 8765)))
    url = f"http://127.0.0.1:{port}"
    print("\n  PCSO Lotto Analyzer is running at", url)
    print("  Database:", db_path() or "(none yet - upload an Excel file in the app)")
    print("  Keep this window open. Press Ctrl+C to stop.\n")
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False)
