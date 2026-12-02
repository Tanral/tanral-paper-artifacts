#!/usr/bin/env python3
"""Airgapped bridge services for Tanral Paper Confirmatory Experiments (C1-C3).

Listens ONLY on the internal Docker bridge gateway (default 172.22.0.1):
1. HTTP CONNECT allowlist proxy on :18228 allowing ONLY:
   - aiplatform.googleapis.com:443  (Gemini 3 Flash Platform API)
   - api.tanral.com:443             (Commercial Online Tanral 2.5.6 API + downloads)
   - realtime.tanral.com:443        (Commercial Online Tanral 2.5.6 realtime wakeup)
   Every allow and block decision is logged to egress_audit.jsonl.
2. Local TCP forwarder on :8837 -> 127.0.0.1:8837 (isolated local tanral_exp server
   for Arm 4 serial_unidir, Arm 5a w1_unidir, Arm 5b bidir, and C3 leave-one-out ablations).
"""

import argparse
import json
import select
import socket
import socketserver
import threading
import time
from pathlib import Path

ALLOWED_TARGETS = {
    ("aiplatform.googleapis.com", 443),
    ("api.tanral.com", 443),
    ("realtime.tanral.com", 443),
}


class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def _pipe(s1: socket.socket, s2: socket.socket) -> None:
    try:
        while True:
            r, _, _ = select.select([s1, s2], [], [], 180.0)
            if not r:
                break
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                (s2 if s is s1 else s1).sendall(data)
    except OSError:
        pass
    finally:
        for s in (s1, s2):
            try:
                s.close()
            except OSError:
                pass


def make_proxy_handler(audit_log: Path):
    lock = threading.Lock()

    def log_event(evt: dict) -> None:
        evt["ts"] = round(time.time(), 3)
        line = json.dumps(evt) + "\n"
        with lock:
            with audit_log.open("a") as f:
                f.write(line)

    class ProxyHandler(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            self.request.settimeout(30.0)
            try:
                raw = b""
                while b"\r\n\r\n" not in raw and len(raw) < 16384:
                    chunk = self.request.recv(4096)
                    if not chunk:
                        return
                    raw += chunk
                header_line = raw.split(b"\r\n", 1)[0].decode("latin1", errors="replace")
                parts = header_line.split()
                if len(parts) < 2:
                    self.request.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                    return
                method, target = parts[0].upper(), parts[1]
                if method != "CONNECT":
                    log_event({"action": "block", "method": method, "target": target, "src": self.client_address[0]})
                    self.request.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 7\r\n\r\nBlocked")
                    return
                if ":" in target:
                    host, port_s = target.rsplit(":", 1)
                    port = int(port_s)
                else:
                    host, port = target, 443
                host_l = host.lower().strip("[]")
                if (host_l, port) not in ALLOWED_TARGETS:
                    log_event({"action": "block", "method": "CONNECT", "host": host_l, "port": port, "src": self.client_address[0]})
                    self.request.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 7\r\n\r\nBlocked")
                    return
                log_event({"action": "allow", "host": host_l, "port": port, "src": self.client_address[0]})
                upstream = socket.create_connection((host_l, port), timeout=20.0)
                self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                self.request.settimeout(None)
                upstream.settimeout(None)
                _pipe(self.request, upstream)
            except Exception as exc:
                log_event({"action": "error", "err": str(exc)[:200], "src": self.client_address[0]})

    return ProxyHandler


def make_forward_handler(dest_host: str, dest_port: int):
    class ForwardHandler(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            try:
                upstream = socket.create_connection((dest_host, dest_port), timeout=10.0)
                _pipe(self.request, upstream)
            except OSError:
                try:
                    self.request.close()
                except OSError:
                    pass

    return ForwardHandler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", default="172.22.0.1")
    ap.add_argument("--proxy-port", type=int, default=18228)
    ap.add_argument("--tanral-port", type=int, default=8837)
    ap.add_argument(
        "--audit-log",
        default=str(Path(__file__).resolve().parent / "egress_audit.jsonl"),
    )
    args = ap.parse_args()

    audit_path = Path(args.audit_log)
    audit_path.parent.mkdir(parents=True, exist_ok=True)

    proxy_srv = ThreadingTCPServer((args.bind, args.proxy_port), make_proxy_handler(audit_path))
    fwd_srv = ThreadingTCPServer((args.bind, args.tanral_port), make_forward_handler("127.0.0.1", args.tanral_port))

    t1 = threading.Thread(target=proxy_srv.serve_forever, daemon=True)
    t2 = threading.Thread(target=fwd_srv.serve_forever, daemon=True)
    t1.start()
    t2.start()
    print(
        f"paper_egress_proxy listening on {args.bind}:{args.proxy_port} "
        f"(allow={sorted(ALLOWED_TARGETS)}) and forward {args.bind}:{args.tanral_port}->127.0.0.1:{args.tanral_port}",
        flush=True,
    )
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        proxy_srv.shutdown()
        fwd_srv.shutdown()


if __name__ == "__main__":
    main()
