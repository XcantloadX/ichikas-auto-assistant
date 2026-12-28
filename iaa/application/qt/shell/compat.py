"""给存量 iaa QML 用的命名垫片。

iaa 的存量页面直接引用 ``IaaApp`` 模块里的 ``TabManager``。接入外壳后，tab 的增删
改切与运行状态都由外壳的 tab 注册表掌握，这里只把 ``TabRegistry`` 按 iaa 的命名
习惯投影一层（``openTab`` / ``setActiveTab`` / ``runControllerAt`` 等），语义仍是
「打开并激活某个 profile 的 tab」。
"""

from __future__ import annotations

import json

from PySide6.QtCore import QObject, Property, Signal, Slot

from kotonebot.app.ui.qt.tabs import PROFILE_TAB, TabRegistry


class IaaShellTabManager(QObject):
    """把外壳 ``TabRegistry`` 按 iaa 的命名习惯投影给存量页面。"""

    tabsChanged = Signal()
    activeTabChanged = Signal()

    def __init__(self, tabs: TabRegistry, parent: QObject | None = None) -> None:
        """
        :param tabs: 外壳的 tab 注册表。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._tabs = tabs
        tabs.tabsChanged.connect(self.tabsChanged)
        tabs.activeTabChanged.connect(self.activeTabChanged)

    # ── 只读属性 ─────────────────────────────────────────────────────────────

    @Property(int, notify=activeTabChanged)
    def activeTabIndex(self) -> int:
        return self._tabs.activeIndex

    @Property(QObject, notify=activeTabChanged)
    def activeRunController(self) -> QObject | None:
        """当前 tab 的 iaa 运行控制器（全局热键用它调用 ``startRegular`` / ``stop``）。"""
        return self._ctrl(self._tabs.activeIndex, 'run')

    @Property(bool, notify=tabsChanged)
    def anyRunning(self) -> bool:
        return self._tabs.anyRunning

    @Property(str, notify=tabsChanged)
    def batchMode(self) -> str:
        return self._tabs.batchMode

    @Property(bool, notify=tabsChanged)
    def stopAllBusy(self) -> bool:
        return self._tabs.stopAllBusy

    # ── 内部 ────────────────────────────────────────────────────────────────

    def _ctrl(self, index: int, key: str) -> QObject | None:
        """按 tab 位置取会话控制器。

        不能直接转调外壳 tab 注册表的同名槽：把「槽的返回值」再从槽里返回给 QML 时，
        PySide 会包一层不透明 wrapper，QML 侧读不到属性也调不到方法（现象是
        ``runCtrl.running`` 变成 undefined）。绕一层拿纯 Python 对象即可。
        """
        entry = self._tabs.tab_at(index)
        if entry is None:
            return None
        session = getattr(entry, 'session', None)
        if session is None:
            return None
        return session.controllers().get(key)

    # ── 槽 ──────────────────────────────────────────────────────────────────

    @Slot(str, result=int)
    def openTab(self, config_name: str) -> int:
        """打开（或激活）某个 profile 的 tab。"""
        return self._tabs.open(config_name)

    @Slot(int)
    def setActiveTab(self, index: int) -> None:
        """切换当前 tab。"""
        self._tabs.activate(index)

    @Slot(str, result=bool)
    def isTabOpen(self, config_name: str) -> bool:
        return self._tabs.index_of(config_name) >= 0

    @Slot(int, result=QObject)
    def runControllerAt(self, index: int) -> QObject | None:
        return self._ctrl(index, 'run')

    @Slot(int, result=QObject)
    def progressBridgeAt(self, index: int) -> QObject | None:
        return self._ctrl(index, 'progress')

    @Slot(int, result=QObject)
    def settingsControllerAt(self, index: int) -> QObject | None:
        return self._ctrl(index, 'settings')

    @Slot(int, result=QObject)
    def logBridgeAt(self, index: int) -> QObject | None:
        return self._ctrl(index, 'log')

    @Slot(result=str)
    def allConfigsJson(self) -> str:
        """全部配置及其 tab 位置与运行状态。"""
        return self._tabs.allConfigsJson()

    @Slot(result=str)
    def availableConfigsJson(self) -> str:
        """尚未打开的配置。"""
        return self._tabs.availableConfigsJson()

    @Slot(result=str)
    def tabsJson(self) -> str:
        """已打开 tab 的精简列表，字段沿用 iaa 旧页面读的 ``configName``。"""
        entries = []
        for index, entry in enumerate(self._tabs.entries()):
            if entry.kind != PROFILE_TAB:
                continue
            entries.append({'configName': entry.key, 'index': index, 'isActive': index == self._tabs.activeIndex})
        return json.dumps(entries, ensure_ascii=False)

    @Slot()
    def startAllSequential(self) -> None:
        self._tabs.startAllSequential()

    @Slot()
    def startAllParallel(self) -> None:
        self._tabs.startAllParallel()

    @Slot()
    def stopAll(self) -> None:
        self._tabs.stopAll()
