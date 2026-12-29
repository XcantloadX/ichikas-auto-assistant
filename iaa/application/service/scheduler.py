"""iaa 运行编排：把设备、进度与横切服务映射为 runner 钩子。"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Any, Callable

from kotonebot.app import (
    ErrorRef,
    RunHandle,
    RunHooks,
    RunRequest,
    RunOutcome,
    TaskRunner,
    TaskSpec,
)
from kotonebot.backend.context import get_context
from kotonebot.client.device import Device, Size
from kotonebot.client.scaler import ProportionalScaler
from kotonebot.errors import DeviceConnectionError, TaskNotFoundError, UserFriendlyError

from iaa.application.service.device_factory import DeviceFactory
from iaa.tasks.registry import TASK_CATALOG
from iaa.context import init as init_config_context
from iaa.context import hub as progress_hub
from iaa.context import set_task_reporter, reset_task_reporter
from iaa.i18n import RESOLVER, normalize_language
from iaa.progress import MessageRef, TaskReporter

if TYPE_CHECKING:
    from iaa.config.base import IaaConfig

    from .iaa_service import IaaService

logger = logging.getLogger(__name__)


class SchedulerService:
    """持有运行句柄，向 GUI / CLI 暴露运行状态与控制。"""

    def __init__(
        self,
        iaa_service: 'IaaService',
        on_thread_start: 'Callable[[], None] | None' = None,
        on_prepare_context: 'Callable[[], None] | None' = None,
    ) -> None:
        self.iaa = iaa_service
        self._thread: threading.Thread | None = None
        self._handle: RunHandle | None = None
        self.__running: bool = False
        self.__stop_requested: bool = False
        self.is_starting: bool = False
        """是否正在启动"""
        self.is_stopping: bool = False
        """是否正在停止"""
        self.on_error: Callable[[Exception], None] | None = None
        """
        任务发生错误时执行的回调函数。注意，调用可能来自其他线程。

        仅在异步执行任务时有效。同步执行任务可自行 try-except。
        """
        self.current_task_id: str | None = None
        """当前正在执行的任务 ID"""
        self.current_task_name: str | None = None
        """当前正在执行的任务名称"""
        self._thread_start_hooks: list[Callable[[], None]] = (
            [on_thread_start] if on_thread_start is not None else []
        )
        """线程启动钩子列表，按注册顺序调用；单个钩子异常不影响后续钩子。"""
        self._on_prepare_context: 'Callable[[], None] | None' = on_prepare_context
        """上下文准备完毕后的钩子（可在此处通过传入回调自定义 ContextVar 初始化逻辑）。"""
        self.device: Device | None = None
        """当前正在执行的任务的设备"""
        self._stop_lifecycle: 'Callable[[], None] | None' = None
        """完成后关闭模拟器的回调，仅本次由 iaa 启动时设置"""
        self._device_factory: DeviceFactory | None = DeviceFactory(iaa_service.config)
        """设备创建入口；GUI 下由 :meth:`set_device_factory` 按 tab 注入，与 config 绑定。"""
        self._runner = TaskRunner(lambda: self._create_device())

    def set_device_factory(self, factory: DeviceFactory | None) -> None:
        """注入设备创建入口；GUI 下按 tab 注入，与 config 绑定。"""
        self._device_factory = factory

    def add_thread_start_hook(self, hook: Callable[[], None]) -> None:
        """追加一个调度器线程启动钩子；先注册先调用，单个钩子异常被隔离并记录。"""
        self._thread_start_hooks.append(hook)

    def _require_device_factory(self) -> DeviceFactory:
        """返回当前设备工厂，未配置时 fast-fail。"""
        if self._device_factory is None:
            raise RuntimeError('DeviceFactory is not available.')
        return self._device_factory

    def _create_device(self) -> Device:
        """创建设备并记录生命周期回调。runner 负责 start / stop。"""
        resolved, device = self._require_device_factory().create_device_for_current_config()
        self._stop_lifecycle = resolved.stop_callback
        device.orientation = 'landscape'
        self.device = device
        return device

    def _sentry_capture_exception(self, exc: Exception, *, task_name: str | None = None) -> None:
        """将异常上报到 Sentry，附加上下文标签、配置和截图。

        用户可预见的错误（UserFriendlyError）不上报 Sentry，仅记日志。
        所有失败静默降级，绝不阻断主流程。

        :param exc: 捕获到的异常。
        :param task_name: 当前任务名称（可选），附加为 Sentry tag。
        """
        from iaa.telemetry import use_sentry  # noqa: PLC0415
        sentry_sdk = use_sentry()

        # UserFriendlyError 是业务侧主动抛出的友好错误，不应上报 Sentry。
        if isinstance(exc, UserFriendlyError):
            return

        with sentry_sdk.isolation_scope() as scope:
            if task_name:
                scope.set_tag('task_name', task_name)

            # 动态上下文（设备平台、模拟器分辨率、进程内存等）
            try:
                from iaa.telemetry import collect_report_context  # noqa: PLC0415
                for key, value in collect_report_context().items():
                    scope.set_tag(key, value)
            except Exception:
                logger.warning('Failed to attach report context.', exc_info=True)

            # 附加当前配置
            try:
                scope.set_extra('config', self.iaa.config.conf.model_dump_json())
            except Exception:
                logger.warning('Failed to attach config to Sentry report.', exc_info=True)

            # 附加共享配置
            try:
                shared = self.iaa.config.shared
                scope.set_extra('shared_config', shared.model_dump_json())
            except Exception:
                logger.warning('Failed to attach shared config to Sentry report.', exc_info=True)

            # 上传截图（仅在用户同意截图上传时）
            try:
                if self.iaa.config.shared.telemetry.upload_screenshot is True:
                    from iaa.telemetry_screenshot import upload_report_screenshot
                    screenshot_id = upload_report_screenshot(self.iaa.config.store)
                    if screenshot_id:
                        scope.set_tag('screenshot_id', screenshot_id)
            except Exception:
                logger.warning('Failed to upload screenshot to Sentry report.', exc_info=True)

            sentry_sdk.capture_exception(exc)

    @property
    def running(self) -> bool:
        """调度器是否正在运行。"""
        return self._handle is not None and self._handle.is_running

    def _notify(self, outcome: RunOutcome, task_count: int) -> None:
        """运行结束后的系统通知。"""
        if task_count == 0 and not outcome.results:
            return
        from iaa.notify import NotificationType, send_notification
        shared_config = self.iaa.config.shared
        language = normalize_language(shared_config.interface.language or 'auto')
        if outcome.reason == 'user_request':
            status = 'interrupted'
        elif outcome.reason == 'error' and not outcome.results:
            status = 'crashed'
        elif outcome.reason == 'error':
            status = 'failed'
        else:
            status = 'success'
        message_map = {
            'success': RESOLVER.resolve('notice.tasks_completed', language=language),
            'interrupted': RESOLVER.resolve('notice.tasks_interrupted', language=language),
            'failed': RESOLVER.resolve('notice.tasks_failed', language=language),
            'crashed': RESOLVER.resolve('notice.tasks_crashed', language=language),
        }
        type_map: dict[str, NotificationType] = {
            'success': 'success',
            'interrupted': 'info',
            'failed': 'error',
            'crashed': 'error',
        }
        send_notification(
            'iaa',
            message_map.get(status, RESOLVER.resolve('notice.tasks_finished', language=language)),
            shared_config.notify,
            type=type_map.get(status, 'info'),
        )

    def _make_hooks(self, tasks: tuple[TaskSpec, ...], run_id: str, config: IaaConfig) -> RunHooks:
        """把设备之外的横切关注点映射为只读观察者。

        :param config: 本次运行的配置快照，运行期间不随 UI 修改变化。
        """
        completed = 0
        reporter: TaskReporter | None = None
        reporter_token: Any = None

        def _on_thread_start() -> None:
            for hook in list(self._thread_start_hooks):
                try:
                    hook()
                except Exception:  # noqa: BLE001
                    logger.exception('调度器线程启动钩子失败。')

        def _on_context_ready() -> None:
            # 设备与 kotonebot Context 已就绪，注入 game-specific 状态。
            from kotonebot.runtime import runtime_config
            from iaa.tasks import R
            from iaa.tasks.globals import data_download

            runtime_config().loop.loop_callbacks = [data_download]
            runtime_config().device.default_logic_resolution = Size(1280, 720)
            runtime_config().device.default_scaler_factory = ProportionalScaler
            init_config_context(config)
            R.current_variant.set(config.game.server)
            if self._on_prepare_context is not None:
                self._on_prepare_context()
            self.__running = True
            self.is_starting = False
            if not tasks:
                return
            if config.developer.screen_recording_enabled:
                try:
                    from iaa.application.service.screen_recorder import start_recording
                    start_recording()
                except Exception as e:
                    logger.warning('Failed to start screen recording: %s', e)

        def _on_task_start(spec: TaskSpec) -> None:
            nonlocal reporter, reporter_token
            self.current_task_id = spec.id
            self.current_task_name = spec.name
            reporter = TaskReporter(
                hub=progress_hub(),
                run_id=run_id,
                task_id=spec.id,
                task_name=spec.name,
            )
            reporter_token = set_task_reporter(reporter)
            reporter.started(
                message=MessageRef('progress.executing'),
                run_total_tasks=len(tasks),
                run_completed_tasks=completed,
            )
            logger.info('Running task: %s (%s)', spec.id, spec.name)

        def _on_task_finish(result) -> None:
            nonlocal completed, reporter
            if reporter is not None:
                if result.status == 'failed':
                    text = str(result.error) if result.error is not None else ''
                    reporter.failed(
                        ErrorRef('error.literal', {'text': text}),
                        message=MessageRef('progress.failed_with_task', {'task': result.task.name}),
                    )
                    logger.error('Task failed: %s: %s', result.task.id, text)
                    self._sentry_capture_exception(result.error, task_name=result.task.name)
                elif result.status == 'interrupted':
                    reporter.failed(
                        ErrorRef('error.literal', {'text': 'KeyboardInterrupt'}),
                        message=MessageRef('progress.interrupted_with_task', {'task': result.task.name}),
                    )
                else:
                    reporter.finished(message=MessageRef('progress.executed'))
                    logger.info('Task finished: %s (%s)', result.task.id, result.task.name)
                reset_task_reporter(reporter_token)
                reporter = None
            completed += 1
            self.current_task_id = None
            self.current_task_name = None

        def _on_finish(outcome: RunOutcome) -> None:
            if config.developer.screen_recording_enabled:
                try:
                    from iaa.application.service.screen_recorder import stop_recording
                    stop_recording()
                except Exception as e:
                    logger.warning('Failed to stop screen recording: %s', e)
            if self._stop_lifecycle is not None and config.device.stop_on_finish:
                try:
                    logger.info('Stopping lifecycle instance.')
                    self._stop_lifecycle()
                except Exception as e:
                    logger.warning('Failed to stop lifecycle instance: %s', e)
            self._stop_lifecycle = None
            self.device = None
            self.__running = False
            self._handle = None
            self._thread = None
            if self.__stop_requested:
                self.is_stopping = False
                self.__stop_requested = False
            self.is_starting = False
            ctx = get_context()
            if ctx is not None:
                vars_flow = ctx.vars.flow
                vars_flow.clear_interrupt()
            if outcome.exception is not None:
                if isinstance(outcome.exception, DeviceConnectionError):
                    logger.exception('Device connection failed: %s', outcome.exception)
                else:
                    logger.exception('Scheduler runner crashed: %s', outcome.exception)
                self._sentry_capture_exception(outcome.exception)
                if self.on_error is not None:
                    try:
                        self.on_error(outcome.exception)
                    except Exception:
                        logger.exception('Error handler raised an exception')
            self._notify(outcome, len(tasks))
            logger.info('Scheduler stopped.')

        return RunHooks(
            on_thread_start=_on_thread_start,
            on_context_ready=_on_context_ready,
            on_task_start=_on_task_start,
            on_task_finish=_on_task_finish,
            on_finish=_on_finish,
        )

    def _start_tasks(
        self,
        tasks: tuple[TaskSpec, ...],
        *,
        thread_name: str,
        run_in_thread: bool = True,
        config: IaaConfig | None = None,
    ) -> None:
        """按 runner 语义执行一次运行。

        :param config: 本次运行的配置快照；为 None 时从当前 live 配置固化。
            运行全程使用该快照，不受运行期间 UI 修改影响。
        """
        if self.running or self.is_starting:
            logger.warning('Scheduler already running, skip start.')
            return
        self.is_starting = True
        if config is None:
            config = self.iaa.config.snapshot()
        request = RunRequest(
            tasks=tasks,
            error_policy='continue' if config.scheduler.continue_on_error else 'stop',
            target_screenshot_interval=config.device.target_screenshot_interval,
            hooks=self._make_hooks(tasks, uuid.uuid4().hex, config),
        )
        if not run_in_thread:
            self._runner.run(request)
            return
        handle = self._runner.start(request)
        if handle.thread is not None:
            handle.thread.name = thread_name
        self._handle = handle
        self._thread = handle.thread

    def start_regular(self, run_in_thread: bool = True) -> None:
        """启动常规任务调度。

        先固化配置快照，再用快照解析任务列表，保证任务解析与任务执行
        使用同一份配置。
        """
        config = self.iaa.config.snapshot()
        self._start_tasks(
            TASK_CATALOG.resolve(config),
            thread_name='IAA-Scheduler',
            run_in_thread=run_in_thread,
            config=config,
        )

    def stop(self, block: bool = False) -> None:
        """请求停止任务执行并回收线程。

        :param block: 是否阻塞直至线程停止。
        """
        if self._handle is None or not self._handle.is_running:
            logger.warning('Scheduler not running, skip stop.')
            return
        self.__stop_requested = True
        self.is_stopping = True
        self._handle.interrupt()
        if block and self._thread is not None:
            self._thread.join()

    def run_single(
        self,
        task_id: str,
        run_in_thread: bool = True,
        args: tuple[Any, ...] | None = None,
        kwargs: dict[str, Any] | None = None,
    ) -> None:
        """运行单个任务。单跑参数通过 partial 固化，不需要额外字段声明。"""
        try:
            spec = TASK_CATALOG.get(task_id)
        except TaskNotFoundError:
            raise ValueError(MessageRef('error.task.unknown_manual', {'task_id': task_id})) from None
        if args or kwargs:
            spec = replace(spec, func=partial(spec.func, *(args or ()), **(kwargs or {})))
        self._start_tasks((spec,), thread_name='IAA-Scheduler-Manual', run_in_thread=run_in_thread)

    def capture_screenshot(self):
        """获取当前设备截图，无运行设备时临时创建并回收。"""
        if self.device is not None:
            return self.device.screenshot()

        logger.info('No active scheduler device. Creating a temporary device for screenshot capture.')
        resolved, device = self._require_device_factory().create_device_for_current_config()
        device.orientation = 'landscape'
        started = False
        try:
            device.start()
            started = True
            return device.screenshot()
        finally:
            if started:
                try:
                    device.stop()
                except Exception:
                    logger.exception('Failed to stop temporary screenshot device.')
            # 若本次由 factory 启动了 lifecycle 实例，截图后一并回收。
            if resolved.stop_callback is not None:
                try:
                    resolved.stop_callback()
                except Exception:
                    logger.exception('Failed to stop temporary screenshot lifecycle.')

    def _get_enabled_tasks(self) -> tuple[TaskSpec, ...]:
        """返回当前配置下参与批量执行的有序任务。"""
        return TASK_CATALOG.resolve(self.iaa.config.conf)
