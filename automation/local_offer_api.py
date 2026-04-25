from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import ThreadingMixIn
from urllib.parse import urlparse


def _load_enrich():
    here = Path(__file__).resolve().parent
    path = here / "enrich_offer.py"
    spec = importlib.util.spec_from_file_location("enrich_offer", str(path))
    if not spec or not spec.loader:
        raise RuntimeError("Cannot load enrich_offer.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)  # type: ignore[attr-defined]
    return mod


_cached_run_enrich = None
_load_error: str | None = None
_enrich_import_lock = threading.Lock()


def ensure_run_enrich():
    global _cached_run_enrich, _load_error
    if _cached_run_enrich is not None:
        return _cached_run_enrich
    if _load_error is not None:
        return None
    with _enrich_import_lock:
        if _cached_run_enrich is not None:
            return _cached_run_enrich
        if _load_error is not None:
            return None
        try:
            mod = _load_enrich()
            _cached_run_enrich = mod.run_enrich
            return _cached_run_enrich
        except Exception as e:
            _load_error = repr(e)
            return None


ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "_logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_OUT = LOG_DIR / "enriched_latest.json"
DEFAULT_STATUS = LOG_DIR / "enrich_status.json"
API_ACCESS_LOG = LOG_DIR / "api_8766_access.log"
PIPELINE_LOG = LOG_DIR / "enrich_pipeline.log"


def _tail_file(path: Path, *, max_lines: int = 50, max_bytes: int = 48_000) -> str:
    if not path.is_file():
        return ""
    try:
        raw = path.read_bytes()
        if len(raw) > max_bytes:
            raw = raw[-max_bytes:]
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        return "\n".join(lines[-max_lines:])
    except OSError:
        return ""


def api_log(message: str) -> None:
    """Pelny log zadan HTTP API (jeden watek = jedna linia; wyjatki osobno)."""
    try:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {message}\n"
        with API_ACCESS_LOG.open("a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def _cors(handler: BaseHTTPRequestHandler) -> None:
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type")


def _write_error_status(status_path: Path, exc: BaseException) -> None:
    try:
        status_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 2,
            "updated_at": time.time(),
            "phase": "error",
            "percent": 0,
            "message": str(exc),
            "detail": repr(exc),
            "log": [str(exc), repr(exc)],
        }
        status_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    """Wiele zadan rownolegle: dlugi POST /api/olx-check-session nie blokuje /api/enrich."""

    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        return

    def do_OPTIONS(self) -> None:  # noqa: N802
        api_log(f"OPTIONS {self.path} client={self.client_address[0]}")
        self.send_response(204)
        _cors(self)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path != "/api/debug-snapshot":
            api_log(f"GET {self.path} client={self.client_address[0]}")
        try:

            if path == "/api/debug-snapshot":
                run = ensure_run_enrich()
                status_preview: dict | None = None
                if DEFAULT_STATUS.exists():
                    try:
                        st = json.loads(DEFAULT_STATUS.read_text(encoding="utf-8"))
                        log = st.get("log") if isinstance(st.get("log"), list) else []
                        status_preview = {
                            "phase": st.get("phase"),
                            "percent": st.get("percent"),
                            "message": st.get("message"),
                            "detail": (st.get("detail") or "")[:500],
                            "log_tail": log[-20:] if log else [],
                            "updated_at": st.get("updated_at"),
                        }
                    except (OSError, json.JSONDecodeError):
                        status_preview = {"error": "status_read_failed"}
                body = {
                    "ok": True,
                    "server_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "enrich_ready": run is not None,
                    "enrich_error": _load_error,
                    "status_preview": status_preview,
                    "api_access_tail": _tail_file(API_ACCESS_LOG, max_lines=45, max_bytes=56_000),
                    "pipeline_tail": _tail_file(PIPELINE_LOG, max_lines=35, max_bytes=40_000),
                }
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                _cors(self)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/api/health":
                run = ensure_run_enrich()
                body = {"ok": True, "enrich_ready": run is not None, "enrich_error": _load_error}
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                _cors(self)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/api/status":
                if not DEFAULT_STATUS.exists():
                    raw = b'{"ok":false,"error":"no_status_yet"}'
                    self.send_response(404)
                else:
                    raw = DEFAULT_STATUS.read_bytes()
                    self.send_response(200)
                _cors(self)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/api/enriched":
                if not DEFAULT_OUT.exists():
                    raw = b'{"ok":false,"error":"no_enriched_yet"}'
                    self.send_response(404)
                else:
                    raw = DEFAULT_OUT.read_bytes()
                    self.send_response(200)
                _cors(self)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            self.send_error(404)
        except Exception as e:
            api_log(f"GET EXCEPTION {self.path}: {e!r}")
            raise

    def _post_olx_check_session(self) -> None:
        api_log("POST /api/olx-check-session START (subprocess do 180s)")
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length:
            self.rfile.read(length)

        script = ROOT / "automation" / "check_olx_session_headless.py"
        state = ROOT / "automation" / "session" / "olx_storage_state.json"
        out = ROOT / "automation" / "session" / "olx_session_status.json"

        if not script.exists():
            err = {"ok": False, "error": "missing_script", "path": str(script)}
            raw = json.dumps(err, ensure_ascii=False).encode("utf-8")
            self.send_response(500)
            _cors(self)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            api_log(f"POST /api/olx-check-session missing script {script}")
            return

        try:
            proc = subprocess.run(
                [sys.executable, str(script), "--state", str(state), "--out", str(out)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=180,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired as e:
            err = {"ok": False, "error": "timeout", "message": str(e)}
            raw = json.dumps(err, ensure_ascii=False).encode("utf-8")
            self.send_response(504)
            _cors(self)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            api_log(f"POST /api/olx-check-session TIMEOUT {e!r}")
            return
        except Exception as e:
            err = {"ok": False, "error": "run_failed", "message": repr(e)}
            raw = json.dumps(err, ensure_ascii=False).encode("utf-8")
            self.send_response(500)
            _cors(self)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            api_log(f"POST /api/olx-check-session RUN_FAIL {e!r}")
            return

        result_obj = None
        if out.exists():
            try:
                result_obj = json.loads(out.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                result_obj = {"ok_parse": False, "raw_hint": "olx_session_status.json nie jest poprawnym JSON"}

        body = {
            "ok": True,
            "exit_code": proc.returncode,
            "result": result_obj,
            "stdout_tail": (proc.stdout or "")[-4000:],
            "stderr_tail": (proc.stderr or "")[-4000:],
        }
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        _cors(self)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
        api_log(f"POST /api/olx-check-session DONE exit={proc.returncode}")

    def do_POST(self) -> None:  # noqa: N802
        api_log(f"POST {self.path} client={self.client_address[0]}")
        try:
            parsed = urlparse(self.path)
            if parsed.path == "/api/olx-check-session":
                self._post_olx_check_session()
                return
            if parsed.path != "/api/enrich":
                self.send_error(404)
                return

            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                self.send_response(400)
                _cors(self)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": "invalid_json"}).encode("utf-8"))
                api_log("POST /api/enrich invalid_json")
                return

            folder = str(payload.get("folder", "")).strip()
            notes = str(payload.get("notes", "")).strip()
            out = str(payload.get("out", "")).strip() or str(DEFAULT_OUT)
            status = str(payload.get("status", "")).strip() or str(DEFAULT_STATUS)

            if not folder:
                self.send_response(400)
                _cors(self)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": "missing_folder"}).encode("utf-8"))
                api_log("POST /api/enrich missing_folder")
                return

            out_path = Path(out).resolve()
            status_path = Path(status).resolve()

            def job() -> None:
                api_log(f"enrich thread START folder={folder[:120]!r} (import w watku)")
                run_fn = ensure_run_enrich()
                if run_fn is None:
                    detail = _load_error or "unknown"
                    api_log(f"enrich thread import FAIL {detail}")
                    try:
                        _write_error_status(
                            status_path,
                            RuntimeError(f"enrich_import_failed: {detail}"),
                        )
                    except Exception:
                        pass
                    return
                try:
                    run_fn(
                        folder=Path(folder).resolve(),
                        notes=notes,
                        out_path=out_path,
                        status_path=status_path,
                    )
                    api_log("enrich thread OK")
                except Exception as e:
                    api_log(f"enrich thread FAIL {e!r}")
                    _write_error_status(status_path, e)

            threading.Thread(target=job, daemon=True).start()

            self.send_response(202)
            _cors(self)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True, "accepted": True}).encode("utf-8"))
            api_log("POST /api/enrich accepted 202")
        except Exception as e:
            api_log(f"POST EXCEPTION {self.path}: {e!r}")
            raise


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 8766), Handler)
    api_log("=== local_offer_api start (ThreadingHTTPServer) ===")
    print("local_offer_api listening on http://127.0.0.1:8766")
    server.serve_forever()


if __name__ == "__main__":
    main()
