# state_store.py
"""robot_state.json を3つのプロセスから安全に読み書きするための小さな部品

robot_client.py / robot_server.py / web_view.py は、同じ robot_state.json を
同時に読み書きします。そのままだと、次の2つの問題が起きます。

1. 上書きで項目が消える: Aが読む → Bが書く → Aが書く と、Bの変更が消える
2. 書きかけを読む: 書き込みの途中で読むと、壊れたJSONを読んでしまう

そこで、書き込みは必ず edit_state() を通し、
- ロック (fcntl.flock) で「読む→直す→書く」を1つずつ順番に行う
- 一時ファイルに書いてから os.replace で入れ替え、書きかけを見せない
ようにしています。読むだけなら read_state() で、ロックは不要です。
"""
import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).parent
STATE_FILE = BASE_DIR / "robot_state.json"
LOG_FILE = BASE_DIR / "agent_log.json"
LOCK_FILE = BASE_DIR / "robot_state.lock"


def write_json_atomic(path: Path, data, indent=None):
    """一時ファイルに書いてから入れ替える（読む側は、古いか新しいかのどちらかだけを見る）"""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_json(path: Path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def read_state(default: dict | None = None) -> dict:
    data = read_json(STATE_FILE, None)
    if isinstance(data, dict):
        return data
    return dict(default or {})


@contextmanager
def edit_state(default: dict | None = None):
    """with edit_state() as data: の中で data を書き換えると、抜けるときに保存される"""
    with open(LOCK_FILE, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data = read_state(default)
            yield data
            write_json_atomic(STATE_FILE, data)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
