"""세종기지 휴대폰 앱 비밀번호 설정용 로컬 서버 (127.0.0.1 전용).

    python sejong-app/tools/serve_build.py [port]     (기본 8816)
      /build      비밀번호 정하기·바꾸기
      /docs/      공개될 잠금 화면 그대로 미리 보기
      /docs/dev   암호화 전 앱 (이 PC에서 확인용)
비밀번호는 브라우저 안에서만 쓰이고 이 서버로 오지 않는다.
"""
import base64
import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import APP, DOCS, KEYF, VAULT, plaintext_app  # noqa: E402
from snapshot import build_snapshot  # noqa: E402

PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8816
_cache = {}


def plain():
    if "html" not in _cache:
        _cache["html"] = plaintext_app(build_snapshot())
    return _cache["html"]


def b64ok(s, n=None):
    raw = base64.b64decode(s, validate=True)
    return n is None or len(raw) == n


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/build"):
            return self._send(200, (APP / "tools" / "build.html").read_bytes(), "text/html; charset=utf-8")
        if p == "/plain":
            return self._send(200, plain(), "text/plain; charset=utf-8")
        if p == "/docs/dev":
            return self._send(200, plain(), "text/html; charset=utf-8")
        if p == "/key":
            if not KEYF.exists() or not VAULT.exists():
                return self._send(404, "{}", "application/json")
            v = json.loads(VAULT.read_text(encoding="utf-8"))
            hdr = {k: v[k] for k in ("kdf", "iter", "salt", "wiv", "wk")}
            hdr["dk"] = KEYF.read_text(encoding="ascii").strip()
            return self._send(200, json.dumps(hdr), "application/json")
        if p == "/docs":
            self.send_response(301); self.send_header("Location", "/docs/"); self.end_headers(); return
        if p.startswith("/docs/"):
            name = p[len("/docs/"):] or "index.html"
            f = (DOCS / name).resolve()
            if DOCS in f.parents and f.is_file():
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                if f.suffix == ".webmanifest":
                    ctype = "application/manifest+json"
                if f.suffix == ".js":
                    ctype = "text/javascript"
                return self._send(200, f.read_bytes(), ctype)
        self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/save":
            return self._send(404, "not found", "text/plain")
        n = int(self.headers.get("Content-Length", "0"))
        if n <= 0 or n > 40_000_000:
            return self._send(400, "bad size", "text/plain")
        try:
            obj = json.loads(self.rfile.read(n))
            v = obj["vault"]
            assert set(v) == {"v", "kdf", "iter", "salt", "wiv", "wk", "iv", "ct", "built"}
            assert v["v"] == 2 and v["kdf"] == "PBKDF2-SHA256" and int(v["iter"]) >= 300_000
            assert b64ok(v["salt"], 16) and b64ok(v["wiv"], 12) and b64ok(v["iv"], 12)
            assert b64ok(v["wk"], 48) and b64ok(v["ct"])
            dk = obj.get("dk")
            if dk is not None:
                assert b64ok(dk, 32)
        except Exception:  # noqa: BLE001
            return self._send(400, "invalid payload", "text/plain")
        VAULT.write_text(json.dumps(v), encoding="utf-8")
        if dk is not None:
            KEYF.write_text(dk, encoding="ascii")
        self._send(200, json.dumps({"ok": True, "bytes": n}), "application/json")

    def log_message(self, fmt, *args):
        sys.stderr.write("[build] " + (fmt % args) + "\n")


class Exclusive(ThreadingHTTPServer):
    allow_reuse_address = False  # 이미 쓰이는 포트에 겹쳐 뜨지 않게 한다 (Windows)

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


if __name__ == "__main__":
    print(f"비밀번호 설정: http://127.0.0.1:{PORT}/build   (잠금 화면 미리 보기: /docs/ , 평문 확인: /docs/dev)", flush=True)
    Exclusive(("127.0.0.1", PORT), H).serve_forever()
