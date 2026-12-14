"""iaa 进度兼容层：实现已上提至 kotonebot.app.progress。

消息与错误一律是外壳的 ``MessageRef`` / ``ErrorRef``（键 + 参数），展示层由
``TextResolver`` 解析；本模块只做再导出与一层按语言渲染的兼容函数。
"""

from __future__ import annotations

from kotonebot.app.progress import (
    DummyPhase,
    DummyTaskReporter,
    ErrorRef,
    MessageRef,
    Phase,
    PhaseRef,
    ProgressHub,
    TaskProgressEvent,
    TaskProgressSnapshot,
    TaskReporter as _AppTaskReporter,
)
from kotonebot.app.progress import ProgressKind as ProgressEventType

from iaa.i18n import RESOLVER


def resolve_ref(value: MessageRef | ErrorRef | str, language: str) -> str:
    """在展示层把消息引用渲染为文本；嵌套引用先递归解析。"""
    return RESOLVER.resolve_ref(value, language=language)


TaskReporter = _AppTaskReporter

__all__ = [
    'DummyPhase',
    'DummyTaskReporter',
    'ErrorRef',
    'MessageRef',
    'Phase',
    'PhaseRef',
    'ProgressEventType',
    'ProgressHub',
    'TaskProgressEvent',
    'TaskProgressSnapshot',
    'TaskReporter',
    'resolve_ref',
]
