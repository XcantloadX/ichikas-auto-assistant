"""给旧页面用的 ``IaaApp`` 单例垫片。

iaa 的存量页面直接引用 ``IaaApp`` 模块里的 ``AppController`` / ``TabManager``。
接入外壳后，tab 的增删改切与运行状态都由外壳的 tab 注册表掌握，这两个对象本身
不再需要——页面重写之前先用垫片把它们接到外壳对象上：

- ``TabManager`` → 外壳 ``TabRegistry`` 加一层 iaa 命名（``openTab`` /
  ``setActiveTab`` / ``runControllerAt`` 等），语义仍是「打开并激活某个 profile
  的 tab」。
- ``AppController`` → 只保留页面实际读到的三个只读属性（版本、资源目录、窗口样式）。

本轮结束时应随页面重写一起删除。
"""

from __future__ import annotations

import json
import platform
import sys

from PySide6.QtCore import QObject, Property, Signal, Slot

from kotonebot.app.ui.qt.tabs import TabRegistry


class IaaShellApp(QObject):
    """``IaaApp.AppController`` 的只读投影。"""

    def __init__(self, version: str, assets_root: str, store, parent: QObject | None = None) -> None:
        """
        :param version: 应用版本号。
        :param assets_root: 资源目录绝对路径。
        :param store: 配置 store，用于读窗口样式偏好。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._version = version
        self._assets_root = assets_root.replace('\\', '/')
        self._store = store

    @Property(str, constant=True)
    def version(self) -> str:
        return self._version

    @Property(str, constant=True)
    def assetsRootPath(self) -> str:
        return self._assets_root

    @Property(str, constant=True)
    def windowStyle(self) -> str:
        """窗口背景样式：非 Windows 一律 ``solid``，Windows 上按偏好与版本兜底。"""
        style = self._store.read_shared().interface.window_style
        if platform.system() != 'Windows':
            return 'solid'
        if style in ('mica', 'acrylic', 'blur', 'solid'):
            return style
        if sys.getwindowsversion().build >= 22000:
            return 'mica'
        return 'solid'


class IaaSchedulePlaceholder(QObject):
    """空日程表。

    外壳的 ``main.qml`` 无条件实例化日程管理对话框，对话框直接绑定 ``Schedule``
    这个全局对象；iaa 本轮不接定时调度，清单里也不声明 ``schedule_store``，于是
    QML 侧会报 ``Schedule is not defined``。这里给一个空实现让对话框能正常绑定，
    入口本身在 iaa 界面上不存在，等外壳按清单有条件加载对话框后删除。
    """

    entriesChanged = Signal()

    @Property(list, constant=True)
    def entries(self) -> list[dict[str, object]]:
        """日程条目，恒为空。"""
        return []

    @Property(list, constant=True)
    def profilesJson(self) -> list[str]:
        """可供选择的 profile，恒为空。"""
        return []

    @Slot(str)
    def addEntry(self, payload: str) -> None:
        """空实现。"""

    @Slot(str, str)
    def updateEntry(self, entry_id: str, payload: str) -> None:
        """空实现。"""

    @Slot(str)
    def removeEntry(self, entry_id: str) -> None:
        """空实现。"""

    @Slot(str, bool)
    def setEntryEnabled(self, entry_id: str, enabled: bool) -> None:
        """空实现。"""


class IaaShellTabManager(QObject):
    """把外壳 ``TabRegistry`` 按 iaa 的命名习惯投影给旧页面。"""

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
        entry = self._tabs.entry_at(index)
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
            if entry.kind != 'profile':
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
