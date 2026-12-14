"""界面语言控制器：读写外壳 ``TextResolver``，不再持有 iaa 私有翻译表。

解析委托给外壳的 :class:`TextResolver`（即 ``Shell.texts``）；切语言时同步写回 iaa
共享设置的 ``interface.language``，并通过 ``languageChanged`` 通知 QML 绑定刷新，
不需要重启窗口。
"""

from __future__ import annotations

import logging
from typing import cast

from PySide6.QtCore import QObject, Property, Signal, Slot

from kotonebot.app.ui.contracts.text import TextResolver
from kotonebot.app.ui.qt.text import TextBridge

from iaa.i18n import RESOLVER

logger = logging.getLogger(__name__)


class I18nController(QObject):
    languageChanged = Signal()

    def __init__(
        self,
        language: str,
        parent: QObject | None = None,
        *,
        resolver: TextResolver | None = None,
        bridge: TextBridge | None = None,
        store: object | None = None,
    ) -> None:
        """
        :param language: 初始界面语言（``auto`` 跟随系统）。
        :param parent: Qt 父对象。
        :param resolver: 外壳文案解析器；缺省用 iaa overlay 对应的内置解析器。
        :param bridge: 外壳 QML 文案桥；切语言时由它发 ``languageChanged``，QML 绑定即时刷新。
        :param store: iaa 配置 store，用于把语言写回共享设置；缺省不落盘。
        """
        super().__init__(parent)
        self._resolver = resolver or RESOLVER
        self._bridge = bridge
        self._store = store
        if language and language != 'auto':
            self._resolver.set_language(language)
        self._language = self._resolver.language

    def _get_language(self) -> str:
        return self._language

    language: str = cast(str, Property(str, _get_language, notify=languageChanged))

    @Slot(str)
    def setLanguage(self, language: str) -> None:
        """切换界面语言：更新解析器、写回共享设置并通知绑定刷新。"""
        if language == self._language:
            return
        if self._bridge is not None:
            self._bridge.setLanguage(language)
            self._language = self._bridge.language
        else:
            self._resolver.set_language(language)
            self._language = language
        if self._store is not None:
            try:
                shared = self._store.read_shared()
                shared.interface.language = language
                self._store.write_shared(shared)
            except Exception:  # noqa: BLE001
                logger.warning('写回界面语言到共享设置失败。', exc_info=True)
        self.languageChanged.emit()

    @Slot(str, result=str)
    def t(self, key: str) -> str:
        """解析一个文案键；缺键返回键名本身。"""
        return self._resolver.resolve(key)
