"""One order at a time across processes. The scheduled engine, "Run scan now" and "Exit today's trades"
are separate processes; holding this lock from the last check until the fill is recorded means the same
shares can't be sold twice. The operating system frees it if a process dies."""
import os
import time
from contextlib import contextmanager

from . import config


class Busy(RuntimeError):
    pass


def _try(f, unlock=False):
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK if unlock else msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_UN if unlock else fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def order_lock(wait=240, name="order.lock"):
    """Waits for the order in progress (a live order takes up to about 75 seconds)."""
    with open(config.DATA / name, "a+") as f:
        end = time.monotonic() + wait
        while True:
            try:
                _try(f)
                break
            except OSError:
                if time.monotonic() >= end:
                    raise Busy("another order is still in progress") from None
                time.sleep(0.2)
        try:
            yield
        finally:
            _try(f, unlock=True)
