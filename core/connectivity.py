"""
KARYA Node — Network Connectivity Monitor
Tracks online/offline state. Notifies the sync queue when connectivity changes.
"""
import asyncio
import socket
from typing import Callable
from datetime import datetime

_online_callbacks: list[Callable] = []
_offline_callbacks: list[Callable] = []
_current_status: bool = True
_check_hosts = [("8.8.8.8", 53), ("1.1.1.1", 53), ("google.com", 80)]


def on_online(fn: Callable):
    _online_callbacks.append(fn)

def on_offline(fn: Callable):
    _offline_callbacks.append(fn)


def check_connectivity() -> bool:
    """Synchronous connectivity check."""
    for host, port in _check_hosts:
        try:
            socket.setdefaulttimeout(3)
            socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port))
            return True
        except Exception:
            continue
    return False


async def connectivity_monitor(interval: int = 15):
    """Background task monitoring network connectivity."""
    global _current_status
    while True:
        is_online = await asyncio.to_thread(check_connectivity)
        if is_online != _current_status:
            _current_status = is_online
            if is_online:
                for cb in _online_callbacks:
                    try:
                        await cb() if asyncio.iscoroutinefunction(cb) else cb()
                    except Exception:
                        pass
            else:
                for cb in _offline_callbacks:
                    try:
                        await cb() if asyncio.iscoroutinefunction(cb) else cb()
                    except Exception:
                        pass
        await asyncio.sleep(interval)


def is_online() -> bool:
    return _current_status


async def get_status() -> dict:
    online = await asyncio.to_thread(check_connectivity)
    return {
        "online": online,
        "checked_at": datetime.utcnow().isoformat(),
        "cached_status": _current_status
    }
