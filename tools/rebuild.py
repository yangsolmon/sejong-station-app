"""저장된 데이터 키로 휴대폰 앱을 최신 자료로 다시 암호화하고, 원하면 GitHub에 올린다.

    python sejong-app/tools/rebuild.py            스냅숏 새로 만들고 docs/vault.json 재암호화
    python sejong-app/tools/rebuild.py --push     위 작업 + git commit/push (바뀐 경우만)
비밀번호가 필요 없다(tools/.datakey 사용). cryptography 패키지가 필요하므로 -I 없이 실행한다.
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import APP, KEYF, VAULT, encrypt_with_datakey, plaintext_app  # noqa: E402
from snapshot import build_snapshot  # noqa: E402

GIT = r"C:\Program Files\Git\cmd\git.exe"


def git(*args):
    return subprocess.run([GIT, *args], cwd=APP, capture_output=True, text=True, encoding="utf-8")


def main():
    if not KEYF.exists() or not VAULT.exists():
        print("아직 비밀번호가 설정되지 않았습니다 (serve_build.py → /build).")
        return 1
    snap = build_snapshot()
    built, n = encrypt_with_datakey(plaintext_app(snap))
    print(f"OK rebuilt {n} chars, snapshot {snap['built']}, vault {built}" + (f", 오류 {snap['errors']}" if snap["errors"] else ""))
    if "--push" in sys.argv and (APP / ".git").exists():
        git("add", "docs")
        if git("diff", "--cached", "--quiet").returncode == 0:
            print("변경 없음")
            return 0
        r = git("commit", "-m", f"자료 갱신 {snap['built']}")
        if r.returncode:
            print("commit 실패:", r.stderr.strip()); return 1
        r = git("push", "-q")
        print("push", "OK" if r.returncode == 0 else "실패: " + r.stderr.strip())
        return r.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
