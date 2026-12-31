"""同步调用方与 nucpot 异步会话 seam 之间的桥(#434 样机,一次性)。

nfmd-check 的库适配器接口是**同步**的(全部调用点都是普通函数调用);nucpot 的会话
seam 是**异步**的(asyncpg 连接池+``async_sessionmaker``)。asyncpg 的连接绑在第一次
用它的那个事件循环上,跨循环用会报错——这正是 seam 自己记的 BUG-22(NFM-4076)。

桥的做法:起一个专职线程跑一个长期事件循环,所有落到 seam 上的协程都提交到这个循环
上执行,调用方线程阻塞等结果。这样不管调用方是 FastAPI 的线程池线程,还是 nfmd-check
自己的后台作业线程,连接池只在同一个循环上被使用。

本模块不建 engine、不定连接池策略——那是 seam 的事。桥只负责「在哪个循环上跑」。
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import threading
from collections.abc import Coroutine
from typing import Any


class LoopBridge:
    """一个进程一个:专职线程+长期事件循环。"""

    def __init__(self, name: str = "nfmd-db-bridge-loop") -> None:
        self._ready = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()
        self._ready.wait()
        assert self._loop is not None

    def _run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._ready.set()
        self._loop.run_forever()

    @property
    def thread_ident(self) -> int:
        """桥线程的标识(读数用:证明库操作确实发生在调用方线程之外的同一个线程上)。"""
        return self._thread.ident

    def run(self, coro: Coroutine[Any, Any, Any], timeout: float | None = None) -> Any:
        """在桥的循环上执行一个协程,阻塞到它结束;协程里抛的异常原样在调用方线程重新抛出。"""
        assert self._loop is not None
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        try:
            return future.result(timeout)
        except concurrent.futures.TimeoutError:
            future.cancel()
            raise
