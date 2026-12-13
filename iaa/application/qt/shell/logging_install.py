"""把进程级输出接进外壳的日志路由。

外壳的 ``LogRouter`` 只负责「日志记录 → 选项卡日志桥」这一跳，终端流、未捕获异常
与 Qt/QML 消息原本由 iaa 自己的 ``LogBridge.install()`` 捕获。这里把这些来源统一
改成写进 ``LogRouter``，于是整个应用只剩一条日志通路：工作线程按 ``bridge_var``
落到所属 tab，其余来源落到 ``default_bridge``（外壳指向当前激活 tab）。
"""

from __future__ import annotations

import logging
import sys
import threading
import traceback
from typing import Callable, cast

from PySide6.QtCore import QtMsgType, qInstallMessageHandler

from kotonebot.app.ui.qt.logging import LogRouter, bridge_var

_QT_MSG_TYPE_NAMES = {
    QtMsgType.QtDebugMsg: 'qt.debug',
    QtMsgType.QtInfoMsg: 'qt.info',
    QtMsgType.QtWarningMsg: 'qt.warning',
    QtMsgType.QtCriticalMsg: 'qt.critical',
    QtMsgType.QtFatalMsg: 'qt.fatal',
}


def _write(router: LogRouter, text: str, stream: str) -> None:
    """把一段文本写进当前线程所属的日志桥，没有桥时丢弃。"""
    if not text:
        return
    bridge = bridge_var.get() or router.default_bridge
    if bridge is None:
        return
    try:
        bridge.write_text(text, stream)
    except Exception:  # noqa: BLE001
        pass


class _RouterStream:
    """把 ``sys.stdout`` / ``sys.stderr`` 转发进日志路由，并保留原始终端输出。"""

    def __init__(self, router: LogRouter, stream_name: str, original: object | None) -> None:
        self._router = router
        self._stream_name = stream_name
        self._original = original

    def write(self, text: str) -> None:
        if self._original is not None:
            try:
                self._original.write(text)  # type: ignore[attr-defined]
                self._original.flush()  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                pass
        _write(self._router, text, self._stream_name)

    def flush(self) -> None:
        if self._original is not None:
            try:
                self._original.flush()  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                pass

    def isatty(self) -> bool:
        return False

    @property
    def encoding(self) -> str:
        return 'utf-8'


class ShellLogInstaller:
    """把外壳日志路由装进 logging、终端流、异常钩子与 Qt 消息系统。"""

    def __init__(self, router: LogRouter) -> None:
        """
        :param router: 外壳的日志路由。
        """
        self._router = router
        self._installed = False
        self._original_stdout: object | None = None
        self._original_stderr: object | None = None
        self._original_excepthook: Callable[..., object] | None = None
        self._original_threading_excepthook: Callable[..., object] | None = None
        self._previous_qt_handler: Callable[..., object] | None = None
        self._qt_state = threading.local()

    def install(self, level: int = logging.INFO) -> None:
        """安装全部钩子（重复调用安全）。"""
        if self._installed:
            return
        self._installed = True

        root = logging.getLogger()
        if self._router not in root.handlers:
            root.addHandler(self._router)
        if root.level > level:
            root.setLevel(level)
        self.drop_contextvar_handlers()

        self._original_stdout = sys.stdout
        self._original_stderr = sys.stderr
        sys.stdout = cast(object, _RouterStream(self._router, 'stdout', sys.__stdout__))
        sys.stderr = cast(object, _RouterStream(self._router, 'stderr', sys.__stderr__))

        self._original_excepthook = sys.excepthook
        sys.excepthook = self._excepthook

        if hasattr(threading, 'excepthook'):
            self._original_threading_excepthook = threading.excepthook
            threading.excepthook = self._threading_excepthook

        self._previous_qt_handler = cast(
            Callable[..., object] | None, qInstallMessageHandler(self._qt_message_handler)
        )

    def drop_contextvar_handlers(self) -> None:
        """摘除 iaa 自己的 ``ContextVarLogHandler``。

        它和外壳 ``LogRouter`` 做的是同一件事：把当前线程绑定到某个日志桥。两者
        同时存在会让同一条记录写两遍，因此统一由外壳路由负责。
        """
        from iaa.application.qt.controllers.log_routing import ContextVarLogHandler

        root = logging.getLogger()
        for handler in [h for h in root.handlers if isinstance(h, ContextVarLogHandler)]:
            root.removeHandler(handler)

    def _excepthook(self, exc_type, exc_value, exc_tb) -> None:
        """主线程未捕获异常：先写日志，再交回原有钩子（保留终端上的提示行为）。"""
        if not issubclass(exc_type, KeyboardInterrupt):
            text = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
            _write(self._router, text, 'stderr')
        if self._original_excepthook is not None:
            self._original_excepthook(exc_type, exc_value, exc_tb)

    def _threading_excepthook(self, args) -> None:
        """子线程未捕获异常：同上。"""
        text = ''.join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        _write(self._router, text, 'stderr')
        if self._original_threading_excepthook is not None:
            self._original_threading_excepthook(args)

    def _qt_message_handler(self, msg_type, context, message: str) -> None:
        """Qt/QML 消息进日志路由，随后交回上一个处理器保留终端输出。"""
        if getattr(self._qt_state, 'active', False):
            return
        self._qt_state.active = True
        try:
            stream = _QT_MSG_TYPE_NAMES.get(msg_type, 'qt')
            text = message.rstrip('\n')
            file = getattr(context, 'file', None)
            line = getattr(context, 'line', 0)
            if file and line and file not in text:
                text = f'{text} ({file}:{line})'
            _write(self._router, text + '\n', stream)

            if self._previous_qt_handler is not None:
                try:
                    self._previous_qt_handler(msg_type, context, message)
                except Exception:  # noqa: BLE001
                    pass
        finally:
            self._qt_state.active = False

    def uninstall(self) -> None:
        """恢复全部钩子。"""
        if not self._installed:
            return
        self._installed = False
        if self._previous_qt_handler is not None:
            try:
                qInstallMessageHandler(self._previous_qt_handler)
            except Exception:  # noqa: BLE001
                pass
            self._previous_qt_handler = None
        if self._original_stdout is not None:
            sys.stdout = self._original_stdout  # type: ignore[assignment]
            self._original_stdout = None
        if self._original_stderr is not None:
            sys.stderr = self._original_stderr  # type: ignore[assignment]
            self._original_stderr = None
        logging.getLogger().removeHandler(self._router)
        if self._original_excepthook is not None:
            sys.excepthook = self._original_excepthook
            self._original_excepthook = None
        if self._original_threading_excepthook is not None:
            threading.excepthook = self._original_threading_excepthook  # type: ignore[assignment]
            self._original_threading_excepthook = None
