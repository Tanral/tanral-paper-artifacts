#!/usr/bin/env python3
"""Minimal open-source HTTP Bare Distributed Mutex baseline server (Always-Queue Lock).

Designed as a clean, auditable single-variable control baseline against Tanral:
  - Enforces strict mutual exclusion per project (acquire blocks on threading.Condition
    until the holder calls release; zero polling).
  - Exchanges ZERO coordination metadata beyond lock ownership:
      * NO peer requirement text
      * NO file-plan / path-overlap graph
      * NO signature-level changeSummary
      * NO contains / PULL_FIRST Git ancestry gate
      * NO post-delivery unidirectional HEAD convergence
  - Records exact acquire / wait / release timestamps for symmetric waiting-share auditing.

Endpoints (HTTP/1.1 JSON):
  POST /v1/lock/acquire  {"project": "<id>", "agent": "<id>", "wait_seconds": 300}
  POST /v1/lock/release  {"project": "<id>", "agent": "<id>"}
  GET  /v1/lock/snapshot?project=<id>
  GET  /v1/health
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class MutexState:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._projects: dict[str, dict] = {}

    def _get(self, project: str) -> dict:
        st = self._projects.get(project)
        if st is None:
            st = {
                "cond": threading.Condition(self._guard),
                "holder": None,
                "waiter_gen": {},
                "completed": set(),
                "events": [],
            }
            self._projects[project] = st
        return st

    def _emit(self, st: dict, agent: str, kind: str, detail: dict | None = None) -> None:
        st["events"].append({
            "id": len(st["events"]) + 1,
            "at": _iso_now(),
            "ts": round(time.time(), 3),
            "agent": agent,
            "kind": kind,
            "detail": detail or {},
        })

    def acquire(self, project: str, agent: str, wait_seconds: float = 300.0) -> dict:
        t0 = time.time()
        with self._guard:
            st = self._get(project)
            if st["holder"] == agent:
                return {"status": "GO", "holder": agent, "waited_seconds": 0.0, "reentrant": True}
            waited = False
            if st["holder"] is not None:
                waited = True
                gen = st["waiter_gen"].get(agent, 0) + 1
                st["waiter_gen"][agent] = gen
                st["cond"].notify_all()
                self._emit(st, agent, "lock_wait_start", {"held_by": st["holder"]})
                deadline = t0 + max(1.0, min(float(wait_seconds), 600.0))
                while st["holder"] is not None and st["holder"] != agent:
                    if st["waiter_gen"].get(agent) != gen:
                        return {
                            "status": "SUPERSEDED",
                            "holder": st["holder"],
                            "waited_seconds": round(time.time() - t0, 3),
                        }
                    rem = deadline - time.time()
                    if rem <= 0:
                        return {
                            "status": "WAIT",
                            "holder": st["holder"],
                            "waited_seconds": round(time.time() - t0, 3),
                        }
                    st["cond"].wait(timeout=rem)
                if st["waiter_gen"].get(agent) != gen:
                    return {
                        "status": "SUPERSEDED",
                        "holder": st["holder"],
                        "waited_seconds": round(time.time() - t0, 3),
                    }
                if st["holder"] == agent:
                    return {"status": "GO", "holder": agent, "waited_seconds": round(time.time() - t0, 3), "reentrant": True}
            st["holder"] = agent
            dur = round(time.time() - t0, 3)
            self._emit(st, agent, "lock_acquired", {"waited": waited, "waited_seconds": dur})
            return {"status": "GO", "holder": agent, "waited_seconds": dur}

    def release(self, project: str, agent: str, reason: str = "done") -> dict:
        with self._guard:
            st = self._get(project)
            was_holder = st["holder"] == agent
            if was_holder:
                st["holder"] = None
                self._emit(st, agent, "lock_released", {"reason": reason})
            else:
                self._emit(st, agent, "lock_release_noop", {"current_holder": st["holder"], "reason": reason})
            st["completed"].add(agent)
            st["cond"].notify_all()
            return {"status": "RELEASED", "was_holder": was_holder, "completed": sorted(st["completed"])}

    def sync_wait(self, project: str, agent: str, expected_peers: int = 2, wait_seconds: float = 300.0) -> dict:
        t0 = time.time()
        with self._guard:
            st = self._get(project)
            st["completed"].add(agent)
            st["cond"].notify_all()
            waited = False
            if len(st["completed"]) < expected_peers:
                waited = True
                self._emit(st, agent, "sync_wait_start", {"completed": sorted(st["completed"]), "expected_peers": expected_peers})
                deadline = t0 + max(1.0, min(float(wait_seconds), 600.0))
                while len(st["completed"]) < expected_peers:
                    rem = deadline - time.time()
                    if rem <= 0:
                        return {
                            "status": "WAIT",
                            "completed": sorted(st["completed"]),
                            "expected_peers": expected_peers,
                            "waited_seconds": round(time.time() - t0, 3),
                        }
                    st["cond"].wait(timeout=rem)
            dur = round(time.time() - t0, 3)
            self._emit(st, agent, "sync_wait_done", {"waited": waited, "waited_seconds": dur, "completed": sorted(st["completed"])})
            return {
                "status": "SYNC_DONE",
                "completed": sorted(st["completed"]),
                "expected_peers": expected_peers,
                "waited_seconds": dur,
            }

    def snapshot(self, project: str) -> dict:
        with self._guard:
            st = self._get(project)
            return {
                "project": project,
                "holder": st["holder"],
                "events": list(st["events"]),
            }


def make_handler(state: MutexState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            pass

        def _send(self, code: int, obj: dict) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/v1/health":
                self._send(200, {"ok": True, "service": "bare-mutex"})
                return
            if parsed.path == "/v1/lock/snapshot":
                qs = parse_qs(parsed.query)
                pid = (qs.get("project") or [""])[0]
                if not pid:
                    self._send(400, {"error": "MISSING_PROJECT"})
                    return
                self._send(200, state.snapshot(pid))
                return
            self._send(404, {"error": "NOT_FOUND"})

        def do_POST(self) -> None:
            n = int(self.headers.get("Content-Length", "0") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}
            pid = str(body.get("project") or "").strip()
            agent = str(body.get("agent") or "").strip()
            if not pid or not agent:
                self._send(400, {"error": "MISSING_PROJECT_OR_AGENT"})
                return
            if self.path == "/v1/lock/acquire":
                ws = float(body.get("wait_seconds", 300.0))
                self._send(200, state.acquire(pid, agent, wait_seconds=ws))
                return
            if self.path == "/v1/lock/release":
                reason = str(body.get("reason") or "done")
                self._send(200, state.release(pid, agent, reason=reason))
                return
            if self.path == "/v1/lock/sync_wait":
                ws = float(body.get("wait_seconds", 300.0))
                ep = int(body.get("expected_peers", 2))
                self._send(200, state.sync_wait(pid, agent, expected_peers=ep, wait_seconds=ws))
                return
            self._send(404, {"error": "NOT_FOUND"})

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8840)
    args = ap.parse_args()
    state = MutexState()
    srv = ThreadingHTTPServer((args.bind, args.port), make_handler(state))
    print(f"bare_mutex_server listening on {args.bind}:{args.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
