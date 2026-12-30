"""iaa 的外壳会话：一个 profile 的服务实例与控制器集合。

外壳按 tab 管理会话：打开 tab 时创建、关闭时销毁。这里把 iaa 原本由
``TabManager._create_entry`` 完成的那套装配搬进会话——同一份 ``TabSession``、
同一套按 tab 隔离的设备工厂、进度桥与控制器，只是挂载点从 iaa 自己的 tab 管理器
换成了外壳的 tab 注册表。

过渡期说明：日志桥用外壳的 :class:`kotonebot.app.ui.qt.logging.LogBridge`，并把
调度器线程绑定到外壳的 ``bridge_var``，让外壳 ``LogRouter`` 成为唯一的路由层。
"""

from __future__ import annotations

import html
import logging
from typing import TYPE_CHECKING, Callable, Mapping

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import QApplication

from kotonebot.app.ui import RunControl
from kotonebot.app.ui.qt.logging import LogBridge, LogRouter
from kotonebot.app.ui.qt.modal import ModalButton

from iaa.application.qt.controllers.progress_bridge import ProgressBridge
from iaa.application.service.tab_session import TabSession
from iaa.config.errors import ProfileValidationError

from .adapters import IaaRunControl

if TYPE_CHECKING:
    from kotonebot.app.profile import ProfileStore
    from kotonebot.app.ui.shell import Shell

    from iaa.application.service.external_scrcpy import ExternalScrcpyManager
    from iaa.config.base import IaaConfig
    from iaa.config.shared import IaaSharedSettings

    from .logging_install import ShellLogInstaller
    from .ui import ShellUi

logger = logging.getLogger(__name__)


class SessionLogSink:
    """会话日志落点：转发到当前日志桥；``detach`` 后丢弃全部写入。

    关闭 tab 后，残留在线程局部 ContextVar 上的绑定仍会调用本落点；detach 保证这些
    写入不再触碰已关闭会话的日志桥，而不是跨线程去解绑 ContextVar。
    """

    def __init__(self, bridge: LogBridge) -> None:
        self._bridge: LogBridge | None = bridge
        self._attached = True

    def write_text(self, text: str, stream: str = 'normal') -> None:
        """追加一段文本；未 detach 时转发给当前日志桥，否则直接丢弃。"""
        if not self._attached:
            return
        bridge = self._bridge
        if bridge is None:
            return
        try:
            bridge.write_text(text, stream)
        except RuntimeError:
            self.detach()

    def detach(self) -> None:
        """停止转发；之后的写入直接丢弃，不再引用原日志桥。"""
        self._attached = False
        self._bridge = None


class _GuiRelay(QObject):
    """把界面操作排队送回 GUI 线程执行。"""

    requested = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.requested.connect(self._run, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _run(self, task: Callable[[], None]) -> None:
        task()


class _ErrorRelay(QObject):
    """把工作线程的错误消息排队送回 GUI 线程展示。"""

    messageRequested = Signal(str)

    def __init__(self, on_show: Callable[[str], None], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._on_show = on_show
        self.messageRequested.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(str)
    def _deliver(self, message: str) -> None:
        self._on_show(message)


class IaaShellSession:
    """外壳视角下的一个 iaa 会话。"""

    def __init__(
        self,
        profile_name: str,
        store: 'ProfileStore[IaaConfig, IaaSharedSettings]',
        router: LogRouter,
        ui: ShellUi,
        installer: ShellLogInstaller,
        parent: QObject | None = None,
    ) -> None:
        """
        :param profile_name: profile 名称。
        :param store: 配置 store。
        :param router: 外壳的日志路由，用于把调度器线程绑定到本 tab 的日志桥。
        :param ui: 外壳界面出口；会话经它弹窗、取提示与当前文案。
        :param installer: 外壳日志安装器；会话用它摘掉 iaa 自己的日志处理器。
        :param parent: 控制器挂靠的父对象。
        """
        self._profile_name = profile_name
        self._store = store
        self._router = router
        self._ui = ui
        self._installer = installer
        self._parent = parent if isinstance(parent, QObject) else None
        self._owner = QObject()
        """控制器缺省 C++ 父对象：从 QML 槽返回时所有权会转给 QML 侧，必须挂住。"""
        self._bundle: TabSession | None = None
        self._run_control = IaaRunControl(lambda: self._scheduler())
        self._controllers: dict[str, object] = {}
        self._log_bridge: LogBridge | None = None
        self._log_sink: SessionLogSink | None = None
        self._external_scrcpy: ExternalScrcpyManager | None = None
        self._shell: Shell | None = None
        self._error_relay = _ErrorRelay(self._show_script_error, self._owner)
        self._gui_relay = _GuiRelay(self._owner)
        self._started = False

    @property
    def profile_name(self) -> str:
        return self._profile_name

    @property
    def bundle(self) -> TabSession | None:
        """底层 iaa 会话；未启动时为 None。"""
        return self._bundle

    @property
    def is_started(self) -> bool:
        """会话是否装配完成；配置校验失败时为 False，外壳据此不挂载 tab。"""
        return self._started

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

        bridge = LogBridge(self._owner)
        sink = SessionLogSink(bridge)

        try:
            bundle = TabSession(self._profile_name, self._store, log_bridge=sink)
        except ProfileValidationError as exc:
            sink.detach()
            self._handle_validation_error(exc)
            return

        self._bundle = bundle
        self._log_bridge = bridge
        self._log_sink = sink
        # TabSession 构造期间 IaaService 可能把 iaa 的 ContextVarLogHandler 挂上 root；
        # 外壳 LogRouter 已承担同样的路由，这里摘掉避免同一条记录写两遍。
        self._installer.drop_contextvar_handlers()

        # 每个 tab 自带设备工厂与 scrcpy 管理器，避免跨 tab 共享连接状态。
        external_scrcpy = ExternalScrcpyManager(bundle.iaa.config)
        self._external_scrcpy = external_scrcpy
        bundle.iaa.scheduler.set_device_factory(
            DeviceFactory(bundle.iaa.config, external_scrcpy=external_scrcpy)
        )

        # iaa 的 ContextVar 与外壳 LogRouter 都绑定到落点；落点在 shutdown 时 detach，
        # 残留的线程局部绑定写向空落点，不再触碰本会话的日志桥。
        bundle.iaa.scheduler.add_thread_start_hook(lambda: self._router.bind(sink))

        parent = self._parent or self._owner
        progress = ProgressBridge(self._language, parent, hub=bundle.progress_hub)
        run = RunController(bundle.iaa, progress, parent, get_language=self._language)
        settings = SettingsController(bundle.iaa, parent, get_language=self._language)
        bundle.iaa.scheduler.on_error = self._on_scheduler_error

        run.scriptAutoWarningRequested.connect(self._on_script_auto_warning)

        shell = self._ui.shell
        if shell is not None:
            shell.languageChanged.connect(self._on_language_changed)
            self._shell = shell

        self._controllers.update(
            {'run': run, 'settings': settings, 'progress': progress, 'log': bridge}
        )
        self._started = True

    def _handle_validation_error(self, exc: ProfileValidationError) -> None:
        """配置校验失败：引导用户重置失败字段或放弃；本 tab 不会被外壳挂载。"""
        self._bundle = None
        if self._log_sink is not None:
            self._log_sink.detach()
        self._log_sink = None
        self._log_bridge = None
        self._controllers.clear()
        self._installer.drop_contextvar_handlers()
        if getattr(self._ui, 'suppress_validation_modal', False):
            # 重置后重开仍校验失败：只由调用方给轻提示，不再叠一层模态框。
            logger.warning(
                '配置校验失败（重开流程中抑制弹窗）：%s', ', '.join(exc.invalid_fields)
            )
            return
        self._dispatch_to_gui(lambda: self._show_validation_modal(exc))

    def _dispatch_to_gui(self, task: Callable[[], None]) -> None:
        """在 GUI 线程执行界面操作。

        启动阶段的 tab 恢复跑在后台线程，弹窗/轻提示都只能回到 GUI 线程做，否则
        会从错误的线程改动 QML 对象。

        :param task: 要在 GUI 线程执行的操作。
        """
        app = QApplication.instance()
        if app is None or QThread.currentThread() == app.thread():
            task()
            return
        self._gui_relay.requested.emit(task)

    def _show_validation_modal(self, exc: ProfileValidationError) -> None:
        """展示「配置校验失败」弹窗，按用户选择重置失败字段并重新打开本 tab。"""
        modal = self._ui.modal
        if modal is None:
            logger.error(
                '配置校验失败：%s\n%s', ', '.join(exc.invalid_fields), exc.error_details
            )
            return

        title = self._ui.resolve('modal.config_reset.title')
        # 弹窗正文是 richText：转义 HTML 并把换行转成 <br>，避免详情被挤成一行或误解析。
        details_html = html.escape(exc.error_details).replace('\n', '<br>')
        content = self._ui.resolve(
            'modal.config_reset.content',
            name=html.escape(self._profile_name),
            fields=html.escape(', '.join(exc.invalid_fields)),
            details=details_html,
        )
        buttons = [
            ModalButton(self._ui.resolve('modal.config_reset.reset'), 'reset', highlighted=True),
            ModalButton(self._ui.resolve('modal.config_reset.no_reset'), 'no_reset'),
        ]
        modal.show(
            title,
            content,
            buttons=buttons,
            dismiss_value='no_reset',
            callback=lambda value: self._on_reset_decision(value, exc),
            rich_text=True,
        )

    def _on_reset_decision(self, value: str, exc: ProfileValidationError) -> None:
        """校验失败弹窗的用户选择：重置失败字段后重新打开本 tab，或就此放弃。"""
        if value != 'reset':
            return
        self._dispatch_to_gui(lambda: self._reset_and_reopen(exc))

    def _reset_and_reopen(self, exc: ProfileValidationError) -> None:
        """重置失败字段；配置恢复可读后重新打开本 tab，否则只提示不再弹窗。"""
        from iaa.config.repair import reset_invalid_fields

        try:
            reset_invalid_fields(self._store, self._profile_name, exc.invalid_fields)
        except Exception:  # noqa: BLE001
            logger.exception('重置失败字段失败：%s', self._profile_name)
            self._report_reset_failed()
            return

        shell = self._ui.shell
        tabs = getattr(shell, 'tabs', None) if shell is not None else None
        if tabs is None:
            logger.warning('外壳未绑定，无法重新打开 tab：%s', self._profile_name)
            return
        # 重开仍失败时由本流程给轻提示，抑制新会话再弹一次校验失败模态框。
        previous = getattr(self._ui, 'suppress_validation_modal', False)
        self._ui.suppress_validation_modal = True
        try:
            opened = tabs.open(self._profile_name)
        except Exception:  # noqa: BLE001
            logger.exception('重新打开 tab 失败：%s', self._profile_name)
            opened = -1
        finally:
            self._ui.suppress_validation_modal = previous
        if opened < 0:
            self._report_reset_failed()

    def _report_reset_failed(self) -> None:
        """重置后仍校验不过：轻提示一条，不再重复弹窗。"""
        text = self._ui.resolve('notice.config_reset_failed')
        notice = self._ui.notice
        if notice is not None:
            notice.show(text)
        else:
            logger.warning(text)

    def _language(self) -> str:
        """界面语言，供进度与设置控制器渲染文案。

        优先取外壳解析器已归一的当前语言（``Shell.setLanguage`` 在发信号前就会更新
        它）；未绑定外壳时再退回共享配置。
        """
        texts = self._ui.texts
        if texts is not None:
            language = getattr(texts, 'language', '')
            if language:
                return str(language)
        try:
            return str(self._store.read_shared().interface.language or 'zh_CN')
        except Exception:  # noqa: BLE001
            return 'zh_CN'

    def _on_language_changed(self) -> None:
        """外壳切换语言后刷新进度桥文案。"""
        progress = self._controllers.get('progress')
        if progress is not None:
            progress.on_language_changed()

    def _on_script_auto_warning(self, text: str) -> None:
        """脚本自动运行警告：排队到 GUI 线程后经外壳轻提示展示。"""
        self._dispatch_to_gui(lambda: self._notify_auto_warning(text))

    def _notify_auto_warning(self, text: str) -> None:
        """展示脚本自动运行警告；轻提示不可用时退回日志。"""
        notice = self._ui.notice
        if notice is not None:
            notice.show('warning', text)
        else:
            logger.warning(text)

    def _on_scheduler_error(self, exc: BaseException) -> None:
        """调度器未捕获异常：记录日志，并把消息排队送回 GUI 线程弹窗。

        回调发生在工作线程，这里只记录与转发；弹窗由 :meth:`_show_script_error` 在
        GUI 线程执行。
        """
        logger.error('任务运行出错：%s', exc, exc_info=exc)
        self._error_relay.messageRequested.emit(str(exc) if exc is not None else '')

    def _show_script_error(self, message: str) -> None:
        """在 GUI 线程展示调度器错误弹窗；模态不可用时退回日志。"""
        modal = self._ui.modal
        if modal is None:
            logger.error('脚本运行错误：%s', message)
            return
        modal.show(
            self._ui.resolve('modal.script_error.title'),
            message,
            buttons=[ModalButton(self._ui.resolve('common.ok'), 'ok', highlighted=True)],
            dismiss_value='ok',
            rich_text=False,
        )

    def shutdown(self) -> None:
        """释放会话持有的设备与计时器。"""
        if not self._started:
            return
        self._started = False

        shell = self._shell
        if shell is not None:
            try:
                shell.languageChanged.disconnect(self._on_language_changed)
            except Exception:  # noqa: BLE001
                logger.exception('断开语言切换信号失败：%s', self._profile_name)
        self._shell = None

        run = self._controllers.get('run')
        if run is not None:
            try:
                run.scriptAutoWarningRequested.disconnect(self._on_script_auto_warning)
            except Exception:  # noqa: BLE001
                pass
            run.stop_refresh()

        progress = self._controllers.get('progress')
        if progress is not None and hasattr(progress, 'close'):
            try:
                progress.close()
            except Exception:  # noqa: BLE001
                logger.exception('关闭进度桥失败：%s', self._profile_name)

        scrcpy = self._external_scrcpy
        self._external_scrcpy = None
        if scrcpy is not None:
            try:
                scrcpy.terminate()
            except Exception:  # noqa: BLE001
                logger.exception('关闭外部 scrcpy 失败：%s', self._profile_name)

        if self._log_sink is not None:
            self._log_sink.detach()
        self._log_sink = None
        self._controllers.clear()
        self._bundle = None
        self._log_bridge = None

    def run_control(self) -> RunControl:
        return self._run_control

    def controllers(self) -> Mapping[str, object]:
        return dict(self._controllers)
