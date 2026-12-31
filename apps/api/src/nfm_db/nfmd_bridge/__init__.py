"""#434 样机:nfmd-check 的直连适配器(宿主侧,一次性)。

进程内共用一座桥(一个线程、一个循环);适配器按需各建。导入本包不建 engine、不起线程,
首次 ``make_session_db()`` 才起桥。
"""

from __future__ import annotations

from .session_db import SessionDb

__all__ = ["SessionDb", "make_session_db"]

_BRIDGE = None


def make_session_db(**kwargs) -> SessionDb:
    global _BRIDGE
    if _BRIDGE is None:
        from .loop import LoopBridge

        _BRIDGE = LoopBridge()
    return SessionDb(bridge=_BRIDGE, **kwargs)
