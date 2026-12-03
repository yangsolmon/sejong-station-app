"""휴대폰 앱 빌드 공용: 평문 앱 만들기, 암호화, 저장.

봉투 암호화(전황 상황판 앱과 같은 방식):
  * 무작위 256비트 데이터 키(DK)로 앱 전체를 AES-256-GCM 암호화
  * 비밀번호는 브라우저에서만 쓰여 PBKDF2-SHA256으로 만든 키가 DK를 감싼다
  * tools/.datakey 에 DK를 이 PC에만 저장(git 제외)해, 비밀번호 없이 자료를 갱신한다
"""
import base64
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
DASH = APP.parent / "sejong-dashboard"
DOCS = APP / "docs"
VAULT = DOCS / "vault.json"
KEYF = APP / "tools" / ".datakey"


def plaintext_app(snapshot: dict) -> str:
    """대시보드 index.html + 스냅숏 = 휴대폰에서 열 완성된 HTML."""
    html = (DASH / "index.html").read_text(encoding="utf-8")
    # 로컬 전용 PWA 연결(매니페스트·아이콘)은 잠금 화면이 맡으므로 뺀다
    html = re.sub(r'<link rel="manifest"[^>]*>\s*', "", html)
    html = re.sub(r'<link rel="(icon|apple-touch-icon)"[^>]*>\s*', "", html)
    snap_js = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    inject = f"<script>window.__SNAP__={snap_js};</script>\n"
    i = html.index("<title>")
    return html[:i] + inject + html[i:]


def encrypt_with_datakey(html: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # pip --user 패키지
    dk = base64.b64decode(KEYF.read_text(encoding="ascii").strip())
    v = json.loads(VAULT.read_text(encoding="utf-8"))
    aes = AESGCM(dk)
    iv = os.urandom(12)
    ct = aes.encrypt(iv, html.encode("utf-8"), None)
    assert aes.decrypt(iv, ct, None).decode("utf-8") == html
    v["iv"] = base64.b64encode(iv).decode("ascii")
    v["ct"] = base64.b64encode(ct).decode("ascii")
    v["built"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    VAULT.write_text(json.dumps(v), encoding="utf-8")
    return v["built"], len(html)
