from __future__ import annotations

import json
import logging
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from kotonebot.app.profile import ProfileStore

from iaa.config.base import IaaConfig
from iaa.config.shared import IaaSharedSettings
from iaa.i18n import RESOLVER, normalize_language

from .config_draft import ConfigDraft
from .settings_controller import _normalize_qt_value

logger = logging.getLogger(__name__)


class PreferencesController(QObject):
    """偏好控制器：草稿模式（kaa 风格表单）。

    偏好页 QML 直写 shared 表单字段：``config`` 暴露 base+dirty 合并视图，
    ``setField`` 写入草稿，``save`` 校验+写盘。
    """

    configChanged = Signal()
    languageChanged = Signal(str)
    dirtyChanged = Signal(bool)
    operationSucceeded = Signal(str)
    operationFailed = Signal(str)

    def __init__(
        self,
        parent,
        store: ProfileStore[IaaConfig, IaaSharedSettings],
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._base: dict[str, Any] = self._store.read_shared().model_dump(mode='json')
        self._draft = ConfigDraft(self._base)
        self._last_issues: list[dict[str, Any]] = []

    def _reload(self) -> None:
        """外部变更 shared 后重建草稿。"""
        self._base = self._store.read_shared().model_dump(mode='json')
        self._draft = ConfigDraft(self._base)
        self._last_issues = []
        self.configChanged.emit()
        self.dirtyChanged.emit(False)

    def _tr(self, key: str, **kwargs: object) -> str:
        # 优先读草稿中的语言：保存成功/失败的提示应使用用户刚选择的语言，
        # 草稿期也能实时预览；草稿缺失该字段时回退到已保存值。
        draft_language = self._draft.get('interface.language')
        if not draft_language:
            draft_language = self._store.read_shared().interface.language
        return RESOLVER.resolve(key, language=normalize_language(draft_language), **kwargs)

    # ── 表单读写 ─────────────────────────────────────────────────────────────

    @Property('QVariantMap', notify=configChanged)
    def config(self) -> dict[str, Any]:
        """草稿视图：base + dirty 合并。"""
        return self._draft.view()

    @Slot(str, 'QVariant')
    def setField(self, path: str, value) -> None:
        """字段进草稿。path 为完整 dot path（相对 shared 根）。"""
        self._draft.set(path, _normalize_qt_value(value))
        self.configChanged.emit()
        self.dirtyChanged.emit(self._draft.is_dirty())

    @Slot(str, 'QVariant')
    def setValue(self, path: str, value) -> None:
        """兼容旧接口：等价于 setField（供 AppController 等非 QML 侧调用）。"""
        self.setField(path, value)

    @Slot(str, 'QVariant')
    def applyPersistedField(self, path: str, value) -> None:
        """外部已落盘的字段同步进草稿，不写盘。"""
        self._draft.apply_persisted(path, _normalize_qt_value(value))
        self.configChanged.emit()
        self.dirtyChanged.emit(self._draft.is_dirty())

    @Slot(result=bool)
    def isDirty(self) -> bool:
        return self._draft.is_dirty()

    @Slot(result=bool)
    def discard(self) -> bool:
        """丢弃未保存编辑。"""
        self._draft.discard()
        self.configChanged.emit()
        self.dirtyChanged.emit(False)
        return True

    @Slot(result=bool)
    def save(self) -> bool:
        """提交草稿：校验 + 写盘。"""
        if not self._draft.is_dirty():
            self.operationSucceeded.emit(self._tr('notice.save_success'))
            return True
        merged = self._draft.view()
        old_language = (self._base.get('interface') or {}).get('language')
        try:
            candidate = IaaSharedSettings.model_validate(merged)
        except Exception as exc:  # noqa: BLE001
            logger.warning('Preferences draft validation failed: %s', exc)
            self.operationFailed.emit(self._tr('notice.save_failed', error=exc))
            return False
        try:
            self._store.write_shared(candidate)
        except Exception as exc:  # noqa: BLE001
            logger.exception('Failed to save preferences')
            self.operationFailed.emit(self._tr('notice.save_failed', error=exc))
            return False
        self._base = candidate.model_dump(mode='json')
        self._draft = ConfigDraft(self._base)
        self._last_issues = []
        self.configChanged.emit()
        self.dirtyChanged.emit(False)
        self.operationSucceeded.emit(self._tr('notice.save_success'))
        # 语言变化时通知 i18n 相关组件刷新
        new_language = candidate.interface.language
        if new_language != old_language:
            self.languageChanged.emit(new_language)
        return True

    @Slot(result=str)
    def validateJson(self) -> str:
        """校验当前草稿，返回 issue 列表 JSON。不提交、不写盘。"""
        try:
            IaaSharedSettings.model_validate(self._draft.view())
            return json.dumps([], ensure_ascii=False)
        except Exception as exc:  # noqa: BLE001
            logger.exception('Failed to validate preferences draft')
            return json.dumps(
                [{'severity': 'error', 'field': None, 'message': f'配置结构无效：{exc}'}],
                ensure_ascii=False,
            )

    # ── 快捷键读取（供全局热键模块使用）────────────────────────────────────────

    @Slot(result=str)
    def hotkeyStart(self) -> str:
        return self._draft.get('hotkeys.start') or ''

    @Slot(result=str)
    def hotkeyStop(self) -> str:
        return self._draft.get('hotkeys.stop') or ''
