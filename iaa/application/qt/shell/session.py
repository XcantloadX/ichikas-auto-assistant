"""iaa 的外壳会话：一个 profile 的服务实例与控制器集合。

外壳按 tab 管理会话：打开 tab 时创建、关闭时销毁。这里把 iaa 原本由
``TabManager._create_entry`` 完成的那套装配搬进会话——同一份 ``TabSession``、
同一套按 tab 隔离的设备工厂、进度桥与控制器，只是挂载点从 iaa 自己的 tab 管理器
换成了外壳的 tab 注册表。

过渡期说明：日志桥用外壳的 :class:`kotonebot.app.ui.qt.logging.LogBridge`，并把
调度器线程绑定到外壳的 ``bridge_var``，让外壳 ``LogRouter`` 成为唯一的路由层。
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Mapping

from PySide6.QtCore import QObject

from kotonebot.app.ui import RunControl
from kotonebot.app.ui.qt.logging import LogBridge, LogRouter

from iaa.application.qt.controllers.progress_bridge import ProgressBridge
from iaa.application.service.tab_session import TabSession

from .adapters import IaaRunControl

if TYPE_CHECKING:
    from kotonebot.app.profile import ProfileStore

    from iaa.config.base import IaaConfig
    from iaa.config.shared import IaaSharedSettings

logger = logging.getLogger(__name__)


class IaaShellSession:
    """外壳视角下的一个 iaa 会话。"""

    def __init__(
        self,
        profile_name: str,
        store: 'ProfileStore[IaaConfig, IaaSharedSettings]',
        router: LogRouter,
        parent: QObject | None = None,
    ) -> None:
        """
        :param profile_name: profile 名称。
        :param store: 配置 store。
        :param router: 外壳的日志路由，用于把调度器线程绑定到本 tab 的日志桥。
        :param parent: 控制器挂靠的父对象。
        """
        self._profile_name = profile_name
        self._store = store
        self._router = router
        self._parent = parent if isinstance(parent, QObject) else None
        self._owner = QObject()
        """控制器缺省 C++ 父对象：从 QML 槽返回时所有权会转给 QML 侧，必须挂住。"""
        self._bundle: TabSession | None = None
        self._run_control = IaaRunControl(lambda: self._scheduler())
        self._controllers: dict[str, object] = {}
        self._log_bridge: LogBridge | None = None
        self._started = False

    @property
    def profile_name(self) -> str:
        return self._profile_name

    @property
    def bundle(self) -> TabSession | None:
        """底层 iaa 会话；未启动时为 None。"""
        return self._bundle

    def log_bridge(self) -> LogBridge | None:
        """本 tab 的日志桥。"""
        return self._log_bridge

    def _scheduler(self):
        return self._bundle.iaa.scheduler if self._bundle is not None else None

    def start(self) -> None:
        """创建 iaa 服务与控制器。"""
        if self._started:
            return
        from iaa.application.qt.controllers.run_controller import RunController
        from iaa.application.qt.controllers.settings_controller import SettingsController
        from iaa.application.service.device_factory import DeviceFactory
        from iaa.application.service.external_scrcpy import ExternalScrcpyManager

        bundle = TabSession(self._profile_name, self._store)
        self._bundle = bundle

        # 每个 tab 自带设备工厂与 scrcpy 管理器，避免跨 tab 共享连接状态。
        external_scrcpy = ExternalScrcpyManager(bundle.iaa.config)
        bundle.iaa.scheduler._device_factory = DeviceFactory(
            bundle.iaa.config, external_scrcpy=external_scrcpy
        )

        bridge = LogBridge(self._owner)
        self._log_bridge = bridge
        # iaa 的 TabSession 把 per-tab 日志桥写进自己的 ContextVar；这里换成外壳桥，
        # 让外壳 LogRouter 与 iaa 侧记录同一个接收端。
        bundle.log_bridge = bridge  # type: ignore[assignment]
        self._bind_worker_logs(bundle, bridge)

        parent = self._parent or self._owner
        progress = ProgressBridge(self._language, parent, hub=bundle.progress_hub)
        run = RunController(bundle.iaa, progress, parent, get_language=self._language)
        settings = SettingsController(bundle.iaa, parent, get_language=self._language)
        bundle.iaa.scheduler.on_error = self._on_scheduler_error

        self._controllers.update(
            {'run': run, 'settings': settings, 'progress': progress, 'log': bridge}
        )
        self._started = True

    def _language(self) -> str:
        """界面语言，供进度与设置控制器渲染文案。"""
        try:
            return str(self._store.read_shared().interface.language or 'zh_CN')
        except Exception:  # noqa: BLE001
            return 'zh_CN'

    def _bind_worker_logs(self, bundle: TabSession, bridge: LogBridge) -> None:
        """把调度器线程绑定到本 tab 的日志桥。

        iaa 的 ``TabSession`` 在调度器线程启动时回调它自己的 hook（写 iaa 的
        ContextVar），这里在其后再绑定外壳的 ``bridge_var``，让外壳 ``LogRouter``
        把该线程的日志送到本 tab。iaa 自己的 ``ContextVarLogHandler`` 由安装器摘除，
        避免同一条记录被写两次。
        """
        scheduler = bundle.iaa.scheduler
        previous = getattr(scheduler, '_on_thread_start', None)

        def hook() -> None:
            if previous is not None:
                previous()
            self._router.bind(bridge)

        scheduler._on_thread_start = hook

    def _on_scheduler_error(self, exc: BaseException) -> None:
        """调度器未捕获异常：写进本 tab 日志。

        回调发生在工作线程，这里只做日志；界面提示留给后续接运行事件流时补。
        """
        logger.error('任务运行出错：%s', exc, exc_info=exc)

    def shutdown(self) -> None:
        """释放会话持有的设备与计时器。"""
        if not self._started:
            return
        self._started = False
        run = self._controllers.get('run')
        timer = getattr(run, '_timer', None)
        if timer is not None:
            try:
                timer.stop()
            except Exception:  # noqa: BLE001
                pass
        progress = self._controllers.get('progress')
        if progress is not None and hasattr(progress, 'close'):
            try:
                progress.close()
            except Exception:  # noqa: BLE001
                logger.exception('关闭进度桥失败：%s', self._profile_name)
        self._controllers.clear()
        self._bundle = None
        self._log_bridge = None

    def run_control(self) -> RunControl:
        return self._run_control

    def controllers(self) -> Mapping[str, object]:
        return dict(self._controllers)
