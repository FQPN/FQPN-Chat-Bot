"""1.22.1 (developers): try the next version on one channel of the website before releasing it.

    sudo /opt/fqpn/venv/bin/python server/testcode.py on  <login> <folder with the new files>
    sudo /opt/fqpn/venv/bin/python server/testcode.py off <login>

on:  makes the test copy (/opt/fqpn/test = the real app + the new files on top), puts the new supervisor (which knows
     about the test copy) into the real app, saves a copy of that channel's data (/srv/fqpn/test-backups), marks the
     channel "code": "test" in users.json and restarts the service. Only that channel runs the new code; the others
     restart on the same code as before (a few seconds).
off: takes the mark away and restarts: that channel is back on the real app. The test copy and the backups stay.
The next release (the nightly update) puts the real supervisor back; a channel still marked then simply runs the
test copy until "off"."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

APP = Path(os.environ.get("FQPN_APP") or "/opt/fqpn/app")
TEST = Path(os.environ.get("FQPN_TEST_APP") or "/opt/fqpn/test")
ROOT = Path(os.environ.get("FQPN_ROOT") or "/srv/fqpn")


def users_doc():
    return json.loads((ROOT / "users.json").read_text(encoding="utf-8"))


def save_doc(doc):
    path = ROOT / "users.json"
    st = path.stat()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chown(tmp, st.st_uid, st.st_gid)
    os.chmod(tmp, st.st_mode & 0o777)
    os.replace(tmp, path)


def find(doc, login):
    for uid, u in (doc.get("users") or {}).items():
        if isinstance(u, dict) and str(u.get("login") or "").lower() == login:
            return uid
    sys.exit(f"STOPPED: {login} isn't on this server's list (sign in on the website once first).")


def main():
    if os.geteuid() != 0:
        sys.exit("Run it with sudo.")
    if len(sys.argv) < 3 or sys.argv[1] not in ("on", "off"):
        sys.exit(__doc__)
    act, login = sys.argv[1], sys.argv[2].lstrip("@").lower()
    doc = users_doc()
    uid = find(doc, login)
    if act == "on":
        new = Path(sys.argv[3]) if len(sys.argv) > 3 else None
        if not new or not (new / "core").is_dir():
            sys.exit("STOPPED: give the folder with the new files (it must have core/ in it).")
        if TEST.exists():
            shutil.rmtree(TEST)
        shutil.copytree(APP, TEST, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        n = 0
        for f in new.rglob("*"):
            if f.is_file():
                dst = TEST / f.relative_to(new)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dst)
                n += 1
        if (new / "server" / "supervisor.py").is_file():
            shutil.copy2(new / "server" / "supervisor.py", APP / "server" / "supervisor.py")
        bk = ROOT / "test-backups" / f"{login}-{time.strftime('%Y-%m-%d-%H%M%S')}"
        shutil.copytree(ROOT / "users" / uid, bk, ignore=shutil.ignore_patterns("server.log*", "*.tmp"))
        st = (ROOT / "users" / uid).stat()
        for p in [bk.parent, bk, *bk.rglob("*")]:
            os.chown(p, st.st_uid, st.st_gid)
        os.chmod(bk.parent, 0o700)
        doc["users"][uid]["code"] = "test"
        save_doc(doc)
        print(f"Test copy made ({n} new files). Backup of {login}'s data: {bk}")
    else:
        doc["users"][uid].pop("code", None)
        save_doc(doc)
        print(f"{login} is back on the real app.")
    if os.environ.get("FQPN_NO_RESTART") != "1":           # (only for its own test)
        subprocess.run(["systemctl", "restart", "fqpn"], check=True)
        time.sleep(8)
    status = json.loads((ROOT / "status.json").read_text(encoding="utf-8")) if (ROOT / "status.json").exists() else {}
    me = ((status.get("bots") or {}).get(uid) or {}) if isinstance(status, dict) else {}
    print(f"{login}: running={me.get('running')} code={me.get('code') or 'real'}")
    others = [b for k, b in (status.get("bots") or {}).items() if k != uid] if isinstance(status, dict) else []
    print(f"Other channels running: {sum(1 for b in others if b.get('running'))} of {len(others)}")


if __name__ == "__main__":
    main()
