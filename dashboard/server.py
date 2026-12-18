"""Local Puzzle Simulator Studio HTTP Server (127.0.0.1:8767, MP4 Range support, hot-reload supervisor)."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import traceback
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse
import urllib.request
import webbrowser

from config import BRAND_DIR, IST_TZ, NY_TZ, OUTPUT_DIR, QUEUES_DIR, ROOT_DIR
from engines.registry import ENGINE_CATALOG, catalog_for_ui, daily_date_dir
from orchestrator.daily_orchestrator import (
    build_daily_batch,
    generate_single_engine,
    remake_pair,
    schedule_daily_batch,
    skip_pair,
    target_queue_date,
)
from publisher.env_loader import load_local_env
from publisher.pair_runner import load_queue

DASHBOARD_DIR = Path(__file__).resolve().parent
INDEX_HTML_PATH = DASHBOARD_DIR / "index.html"
DAILY_OUTPUT_DIR = OUTPUT_DIR / "daily"
DEFAULT_PORT = 8767


def list_queue_dates(queues_dir: Path = QUEUES_DIR) -> list[str]:
    if not queues_dir.exists():
        return []
    dates: list[str] = []
    for p in queues_dir.glob("queue_*.json"):
        m = re.match(r"^queue_(\d{4}-\d{2}-\d{2})\.json$", p.name)
        if m:
            dates.append(m.group(1))
    return sorted(dates, reverse=True)


def _media_url_for_path(file_path: Path, daily_root: Path = DAILY_OUTPUT_DIR) -> str | None:
    try:
        rel = file_path.resolve().relative_to(daily_root.resolve())
    except ValueError:
        return None
    rel_posix = "/".join(quote(part) for part in rel.parts)
    return f"/media/{rel_posix}"


def _serialize_pair_for_ui(pair: dict[str, Any], daily_root: Path = DAILY_OUTPUT_DIR) -> dict[str, Any]:
    out = dict(pair)
    q_url = _media_url_for_path(Path(pair["question_png"]), daily_root) if pair.get("question_png") else None
    r_url = _media_url_for_path(Path(pair["reel_mp4"]), daily_root) if pair.get("reel_mp4") else None
    out["question_url"] = q_url
    out["reel_url"] = r_url

    try:
        r_et = datetime.fromisoformat(str(pair["reel_publish_at_et"]))
        i_et = datetime.fromisoformat(str(pair["image_publish_at_et"]))
        out["reel_et_label"] = r_et.strftime("%I:%M %p %Z")
        out["reel_ist_label"] = r_et.astimezone(IST_TZ).strftime("%I:%M %p IST")
        out["image_et_label"] = i_et.strftime("%I:%M %p %Z")
        out["image_ist_label"] = i_et.astimezone(IST_TZ).strftime("%I:%M %p IST")
    except Exception:
        out["reel_et_label"] = ""
        out["reel_ist_label"] = ""
        out["image_et_label"] = ""
        out["image_ist_label"] = ""
    return out


class StudioRuntime:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.job_running = False
        self.job_label = ""
        self.last_error = ""
        self.last_message = ""
        self.should_exit = False
        self.active_batch_dates: list[str] = []


def build_state_payload(
    date_str: str | None = None,
    *,
    runtime: StudioRuntime | None = None,
    queues_dir: Path = QUEUES_DIR,
    daily_root: Path = DAILY_OUTPUT_DIR,
) -> dict[str, Any]:
    env = load_local_env()
    default_d = target_queue_date().isoformat()
    chosen_d = date_str or default_d
    qdata = load_queue(chosen_d, queues_dir)
    pairs_raw = qdata.get("pairs", [])
    pairs_ui = [_serialize_pair_for_ui(p, daily_root) for p in pairs_raw]

    d_dir = daily_date_dir(chosen_d, daily_root)
    child_dirs = sorted(p.name for p in d_dir.iterdir() if p.is_dir()) if d_dir.exists() else []
    q_dates = list_queue_dates(queues_dir)

    pub_flag = (os.getenv("PUBLISH_ENABLED") or env.get("PUBLISH_ENABLED") or "false").strip().lower() in (
        "1", "true", "yes", "on"
    )
    return {
        "page_name": "Puzzle Simulator",
        "page_handle": "@PuzzleSimulator",
        "default_date": default_d,
        "chosen_date": chosen_d,
        "queued_dates": q_dates,
        "daily_dir": str(d_dir),
        "daily_dir_exists": d_dir.exists(),
        "engine_folders_count": len(child_dirs),
        "total_catalog_count": len(ENGINE_CATALOG),
        "implemented_count": sum(1 for e in ENGINE_CATALOG if e.implemented),
        "catalog": catalog_for_ui(),
        "pairs": pairs_ui,
        "publish_enabled": pub_flag,
        "job_running": runtime.job_running if runtime else False,
        "job_label": runtime.job_label if runtime else "",
        "last_error": runtime.last_error if runtime else "",
        "last_message": runtime.last_message if runtime else "",
    }


def _git_sync_state(date_str: str) -> str:
    cmds = [
        ["git", "add", "state/queues/"],
        ["git", "commit", "-m", f"chore(state): schedule {date_str}"],
        ["git", "push", "origin", "main"],
    ]
    for idx, c in enumerate(cmds):
        res = subprocess.run(c, cwd=str(ROOT_DIR), capture_output=True, text=True)
        if idx == 1 and "nothing to commit" in (res.stdout + res.stderr).lower():
            return "State already up to date in git."
        if res.returncode != 0:
            return f"Git note ({' '.join(c)}): {(res.stderr or res.stdout).strip()[:240]}"
    return "Pushed updated state/queues to origin/main."


class StudioHandler(BaseHTTPRequestHandler):
    runtime: StudioRuntime
    server_instance: ThreadingHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8") or "{}")

    def _serve_file_with_range(self, target: Path) -> None:
        if not target.exists() or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        size = target.stat().st_size
        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            spec = range_hdr[6:].split(",")[0].strip()
            s_str, _, e_str = spec.partition("-")
            start = int(s_str) if s_str else 0
            end = int(e_str) if e_str else size - 1
            end = min(end, size - 1)
            if start > end or start < 0:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            chunk_len = end - start + 1
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(chunk_len))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with target.open("rb") as fh:
                fh.seek(start)
                self.wfile.write(fh.read(chunk_len))
            return

        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            if not INDEX_HTML_PATH.exists():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            raw = INDEX_HTML_PATH.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if path.startswith("/brand/"):
            rel = unquote(path[len("/brand/"):]).lstrip("/")
            target = (BRAND_DIR / rel).resolve()
            if BRAND_DIR.resolve() not in target.parents:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target)
            return

        if path.startswith("/media/"):
            rel = unquote(path[len("/media/"):]).lstrip("/")
            target = (DAILY_OUTPUT_DIR / rel).resolve()
            if DAILY_OUTPUT_DIR.resolve() not in target.parents:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target)
            return

        if path == "/api/state":
            qs = parse_qs(parsed.query)
            date_str = (qs.get("date") or [None])[0]
            self._send_json(build_state_payload(date_str, runtime=self.runtime))
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def _run_bg(self, label: str, fn: Any) -> None:
        with self.runtime.lock:
            if self.runtime.job_running:
                self._send_json({"ok": False, "error": f"Busy: {self.runtime.job_label}"}, status=409)
                return
            self.runtime.job_running = True
            self.runtime.job_label = label
            self.runtime.last_error = ""
            self.runtime.last_message = ""

        def _worker() -> None:
            try:
                msg = fn()
                with self.runtime.lock:
                    self.runtime.last_message = str(msg or "Done")
            except Exception as exc:
                traceback.print_exc()
                with self.runtime.lock:
                    self.runtime.last_error = str(exc)
            finally:
                with self.runtime.lock:
                    self.runtime.job_running = False
                    self.runtime.job_label = ""

        threading.Thread(target=_worker, daemon=True).start()
        self._send_json({"ok": True, "started": label})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        body = self._read_json_body()

        if path == "/api/shutdown":
            self.runtime.should_exit = True
            self._send_json({"ok": True})
            threading.Thread(target=self.server_instance.shutdown, daemon=True).start()
            return

        if path == "/api/build":
            start_d = str(body.get("date") or target_queue_date().isoformat())
            days = max(1, min(5, int(body.get("days") or 1)))
            pair_count = max(1, min(5, int(body.get("pair_count") or 5)))

            def _job() -> str:
                d0 = date.fromisoformat(start_d)
                built_dates: list[str] = []
                for off in range(days):
                    ds = (d0 + timedelta(days=off)).isoformat()
                    build_daily_batch(ds, pair_count=pair_count)
                    built_dates.append(ds)
                self.runtime.active_batch_dates = built_dates
                return f"Built {days} day(s) ({', '.join(built_dates)}) with 33 engine folders each."

            self._run_bg(f"Building {start_d} ({days}d)", _job)
            return

        if path == "/api/generate_engine":
            d_str = str(body.get("date") or target_queue_date().isoformat())
            eng_id = str(body.get("engine_id") or "01_rolling_curves_tusi_couple")
            slot_num = int(body.get("slot_num") or 1)
            raw_seed = body.get("seed")
            seed = int(raw_seed) if raw_seed not in (None, "") else None

            def _job() -> str:
                rec = generate_single_engine(eng_id, date_str=d_str, slot_num=slot_num, seed=seed)
                return f"Generated {eng_id} (seed={rec['seed']}) inside output/daily/{d_str}/{eng_id}/"

            self._run_bg(f"Generating {eng_id}", _job)
            return

        if path == "/api/remake":
            d_str = str(body.get("date") or target_queue_date().isoformat())
            pair_id = str(body["pair_id"])
            override_eng = body.get("engine_id") or None
            raw_seed = body.get("seed")
            seed = int(raw_seed) if raw_seed not in (None, "") else None

            def _job() -> str:
                rec = remake_pair(d_str, pair_id, override_engine_id=override_eng, seed=seed)
                return f"Remade {pair_id} with {rec['engine_id']} (seed={rec['seed']})"

            self._run_bg(f"Remaking {pair_id}", _job)
            return

        if path == "/api/skip":
            d_str = str(body.get("date") or target_queue_date().isoformat())
            pair_id = str(body["pair_id"])
            rec = skip_pair(d_str, pair_id)
            self._send_json({"ok": True, "pair": rec})
            return

        if path == "/api/schedule":
            d_str = str(body.get("date") or target_queue_date().isoformat())
            sync_git = bool(body.get("sync_git", True))

            def _job() -> str:
                res = schedule_daily_batch(d_str)
                git_note = _git_sync_state(d_str) if (sync_git and res.get("publish_enabled")) else "Dry-run (PUBLISH_ENABLED=false); git push skipped."
                return f"Scheduled {len(res['scheduled'])} pair(s) for {d_str}. {git_note}"

            self._run_bg(f"Scheduling {d_str}", _job)
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def _run_worker(host: str, port: int, open_browser: bool) -> None:
    runtime = StudioRuntime()

    class BoundHandler(StudioHandler):
        pass

    BoundHandler.runtime = runtime
    srv = ThreadingHTTPServer((host, port), BoundHandler)
    BoundHandler.server_instance = srv
    url = f"http://{host}:{port}"
    print(f"[Puzzle Studio] Serving on {url}")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    finally:
        srv.server_close()


def _py_mtimes() -> dict[Path, float]:
    out: dict[Path, float] = {}
    for folder in (ROOT_DIR, ROOT_DIR / "core", ROOT_DIR / "engines", ROOT_DIR / "orchestrator", ROOT_DIR / "publisher", ROOT_DIR / "dashboard"):
        if not folder.exists():
            continue
        for p in folder.glob("*.py"):
            try:
                out[p] = p.stat().st_mtime
            except OSError:
                pass
    return out


def _run_supervisor(host: str, port: int, open_browser: bool) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT_DIR)
    first_launch = True
    while True:
        cmd = [sys.executable, "-m", "dashboard.server", "--worker", "--host", host, "--port", str(port)]
        if open_browser and first_launch:
            cmd.append("--open")
        first_launch = False
        proc = subprocess.Popen(cmd, cwd=str(ROOT_DIR), env=env)
        snap = _py_mtimes()
        reloading = False
        while proc.poll() is None:
            time.sleep(0.5)
            cur = _py_mtimes()
            changed = [p for p, mt in cur.items() if snap.get(p) != mt]
            if changed:
                print(f"[Studio] Reloading after edit to {changed[0].name}...")
                reloading = True
                try:
                    req = urllib.request.Request(f"http://{host}:{port}/api/shutdown", data=b"{}", method="POST")
                    urllib.request.urlopen(req, timeout=3).read()
                except Exception:
                    pass
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
                    else:
                        proc.kill()
                break
        if not reloading:
            break


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Puzzle Simulator Local Studio Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--worker", action="store_true")
    args = parser.parse_args(argv)

    if args.worker:
        _run_worker(args.host, args.port, args.open)
    else:
        _run_supervisor(args.host, args.port, args.open)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
