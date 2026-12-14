"""把 iaa 的服务、配置与外观投影到外壳契约上。

每个适配器都只做转发，不复制业务逻辑：外壳通过它读 iaa 的配置，写回也走 iaa 的
store，从而保证磁盘格式这一不变式仍由 iaa 掌握。
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Callable

from kotonebot.app.ui import (
    AppearanceSource,
    ConfigAdapter,
    RunControl,
    TaskItem,
    TaskLaunchPolicy,
    TaskViewSource,
)

_QML_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'qml')
"""iaa 自有 QML 目录：任务配置界面需要给它一个绝对路径。"""

LAUNCH_POLICIES: dict[str, TaskLaunchPolicy] = {
    'auto_live': TaskLaunchPolicy(
        mode='configure',
        configure_component=os.path.join(_QML_DIR, 'dialogs', 'AutoLiveDialog.qml'),
    ),
    'main_story': TaskLaunchPolicy(
        mode='confirm',
        confirm_title_key='control.main_story_confirm.title',
        confirm_content_key='control.main_story_confirm.content',
    ),
}
"""需要先确认或先配置才能启动的任务；其余任务一律直接启动。"""

if TYPE_CHECKING:
    from kotonebot.app.profile import ProfileStore

    from iaa.application.service.scheduler import SchedulerService
    from iaa.config.base import IaaConfig
    from iaa.config.shared import IaaSharedSettings


class IaaRunControl(RunControl):
    """把 :class:`SchedulerService` 投影为外壳的运行控制面。

    会话在 ``start()`` 里才开始持有调度器，因此这里接受调度器本身，也接受一个
    返回它的取值函数（会话尚未启动时返回 None，控制面按空闲处理）。
    """

    def __init__(self, scheduler: 'SchedulerService | Callable[[], SchedulerService | None]') -> None:
        """
        :param scheduler: iaa 的任务调度服务，或返回它的取值函数。
        """
        self._scheduler_ref = scheduler

    def _scheduler(self) -> 'SchedulerService | None':
        """当前调度器；会话未启动时为 None。"""
        if callable(self._scheduler_ref):
            return self._scheduler_ref()
        return self._scheduler_ref

    @property
    def is_running(self) -> bool:
        scheduler = self._scheduler()
        return bool(scheduler is not None and scheduler.running)

    @property
    def is_paused(self) -> bool:
        # iaa 的调度器没有暂停语义，外壳据此隐藏暂停按钮。
        return False

    @property
    def is_stopping(self) -> bool:
        scheduler = self._scheduler()
        return bool(scheduler is not None and getattr(scheduler, 'is_stopping', False))

    @property
    def current_task_name(self) -> str:
        # TODO: 调度器目前不对外暴露当前任务名，接到运行事件流后补齐。
        return ''

    def start_all(self) -> None:
        scheduler = self._scheduler()
        if scheduler is not None:
            scheduler.start_regular()

    def start_task(self, task_id: str) -> None:
        scheduler = self._scheduler()
        if scheduler is not None:
            scheduler.run_single(task_id)

    def stop(self) -> None:
        scheduler = self._scheduler()
        if scheduler is not None:
            scheduler.stop()

    def pause(self) -> None:
        raise NotImplementedError('iaa 的调度器不支持暂停。')

    def resume(self) -> None:
        raise NotImplementedError('iaa 的调度器不支持恢复。')


class IaaConfigAdapter(ConfigAdapter):
    """把 iaa 的 :class:`ProfileStore` 暴露为外壳的配置适配器。"""

    def __init__(self, store: 'ProfileStore[IaaConfig, IaaSharedSettings]') -> None:
        """
        :param store: iaa 的配置 store。
        """
        self._store = store

    def list(self) -> list[str]:
        return self._store.list()

    def read_raw(self, name: str) -> dict[str, Any]:
        return self._store.read_raw(name)

    def create(self, name: str) -> None:
        self._store.create(name)

    def remove(self, name: str) -> None:
        self._store.remove(name)

    def rename(self, old_name: str, new_name: str) -> None:
        self._store.rename(old_name, new_name)

    def read_shared(self) -> object:
        return self._store.read_shared()

    def write_shared(self, shared: object) -> None:
        self._store.write_shared(shared)  # type: ignore[arg-type]


class IaaAppearance(AppearanceSource):
    """从共享偏好读外观。"""

    def __init__(self, store: 'ProfileStore[IaaConfig, IaaSharedSettings]') -> None:
        """
        :param store: iaa 的配置 store。
        """
        self._store = store

    def _interface(self) -> Any:
        return self._store.read_shared().interface

    def window_style(self) -> str:
        # TODO: 入口目前还有一段按 Windows 版本兜底的窗口样式逻辑，
        # 接线时把它挪到这里，让外壳与入口读到同一个值。
        return str(self._interface().window_style or '')

    def color_scheme(self) -> str:
        return str(self._interface().color_scheme or 'auto')

    def theme_color(self) -> str | None:
        return self._interface().theme_color

    def language(self) -> str:
        return str(self._interface().language or 'zh_CN')

    def save_language(self, language: str) -> None:
        """把界面语言写回共享设置；外壳 ``Shell.setLanguage`` 切换时调用。"""
        shared = self._store.read_shared()
        shared.interface.language = language
        self._store.write_shared(shared)


class IaaTaskSource(TaskViewSource):
    """按任务目录顺序投影 iaa 的任务。"""

    def __init__(self, texts: Any = None) -> None:
        """
        :param texts: 文案解析器；给出时任务名按 ``task.<id>`` 键取译文，否则用目录里的字面量。
        """
        self._texts = texts

    def _name(self, task_id: str, fallback: str) -> str:
        """任务展示名：有解析器时走文案键，保证切语言后跟着变。"""
        if self._texts is None:
            return fallback
        return self._texts.resolve(f'task.{task_id}')

    def tasks(self) -> tuple[TaskItem, ...]:
        """返回任务目录中的全部任务，展示名与顺序取自目录声明。"""
        from iaa.tasks.registry import TASK_CATALOG

        # 以下划线开头的 id 是内部/调试任务，与 RunController.tasksStateJson 的既有
        # 口径一致：不在主界面展示。
        return tuple(
            TaskItem(
                id=spec.id,
                name=self._name(spec.id, spec.name),
                description=spec.description,
                policy=LAUNCH_POLICIES.get(spec.id, TaskLaunchPolicy()),
            )
            for spec in TASK_CATALOG.all()
            if not spec.id.startswith('_')
        )

    def set_enabled(self, task_id: str, enabled: bool) -> None:
        """写入任务的启用状态。

        任务页目前不提供开关（``enabled`` 恒为 None），这里保留接口以便后续接上
        设置页的启用状态。
        """
        raise ValueError(f"任务 '{task_id}' 没有启用开关。")
