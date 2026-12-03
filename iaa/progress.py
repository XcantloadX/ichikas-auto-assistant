"""iaa 进度兼容层：实现已上提至 kotonebot.app.progress。"""

from typing import Protocol, runtime_checkable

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

from iaa.i18n import TStr, translate


@runtime_checkable
class Translatable(Protocol):
    """可在展示层解析的消息引用。"""

    key: str
    params: dict[str, object]


def resolve_ref(value: MessageRef | ErrorRef | str, language: str) -> str:
    """在展示层把消息引用渲染为文本。嵌套引用先递归解析。"""
    if isinstance(value, str):
        return value
    params = {
        key: resolve_ref(item, language) if isinstance(item, (MessageRef, ErrorRef)) else item
        for key, item in value.params.items()
    }
    if value.key == 'literal':
        if 'zh_CN' in params and 'en_US' in params:
            return TStr(zh_CN=str(params['zh_CN']), en_US=str(params['en_US'])).resolve(language)
        return str(params.get('text', ''))
    if value.key in ('text.literal', 'error.literal'):
        return str(params.get('text', ''))
    return translate(language, value.key, **params)


class TaskReporter(_AppTaskReporter):
    """把 iaa 的 TStr 转换为消息引用的 reporter。"""

    def to_message_ref(self, value: object) -> MessageRef:
        """TStr 转为 (key, params)；无 key 的字面文案保留双语内容。"""
        if isinstance(value, TStr):
            if value.key:
                return MessageRef(value.key, value.params)
            return MessageRef('literal', {'zh_CN': value.zh_CN, 'en_US': value.en_US})
        return super().to_message_ref(value)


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
    'Translatable',
    'resolve_ref',
    'TStr',
]
