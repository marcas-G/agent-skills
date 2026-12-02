"""Small POSIX supervisor primitives; no Docker or agent dependencies."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import time


class SupervisorBusy(RuntimeError):
    pass


@contextmanager
def repository_lock(path: Path, timeout: float = 0):
    # Do not unlink the lock file: all processes must lock the same inode.
    try:
        import fcntl
    except ImportError as exc:
        raise SupervisorBusy("OptLoop requires a POSIX host (Linux, macOS or WSL)") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    with path.open("a", encoding="utf-8") as stream:
        while True:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise SupervisorBusy("Supervisor is active; stop request may still be pending")
                time.sleep(0.1)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def lock_is_held(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        with repository_lock(path):
            return False
    except SupervisorBusy:
        return True


def atomic_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp = Path(raw)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def tail_text(path: Path, max_lines: int = 400, max_bytes: int = 256 * 1024) -> str:
    try:
        with path.open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - max_bytes))
            data = stream.read(max_bytes)
    except FileNotFoundError:
        return ""
    if size > max_bytes and b"\n" in data:
        data = data.split(b"\n", 1)[1]
    lines = data.decode("utf-8", errors="replace").splitlines()[-max_lines:]
    return "\n".join(lines) + ("\n" if lines else "")
