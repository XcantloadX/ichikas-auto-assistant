"""配置服务：持有当前档案与 store，负责档案切换与共享偏好读写。"""

import logging
from typing import Callable

from pydantic import ValidationError

from kotonebot.app.profile import ProfileStore

from kotonebot.app.progress import ErrorRef

from iaa.config.base import IaaConfig
from iaa.config.errors import ProfileValidationError, get_invalid_field_names
from iaa.config.shared import IaaSharedSettings

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_NAME = 'default'


class ConfigService:
    """当前档案与共享偏好的读写入口。

    一个进程内应只创建一个 store，并把它注入到所有 ConfigService 实例，
    否则各实例的共享偏好缓存会互相覆盖。
    """

    def __init__(
        self,
        store: ProfileStore[IaaConfig, IaaSharedSettings],
        config_name: str | None = None,
        is_running: 'Callable[[], bool] | None' = None,
    ) -> None:
        """构造配置服务。

        :param store: 配置 store，由应用入口创建后注入。
        :param config_name: 指定档案名称；为 None 时沿用上次使用的档案。
        :param is_running: 调度器运行状态查询函数，用于阻止运行中切换档案。
        """
        # is_running: 由 IaaService 在构造完 SchedulerService 后注入。
        self._store = store
        self._is_running = is_running or (lambda: False)

        name = config_name or self.shared.profiles.last_used
        if name is None:
            name = self._first_available_name()
            shared = self.shared
            shared.profiles.last_used = name
            self._store.write_shared(shared)

        try:
            self.conf = self._load(name, create_if_missing=self._should_create(name))
        except FileNotFoundError:
            # 上次使用的档案已被删除，回退到第一个可用档案。
            name = self._first_available_name()
            shared = self.shared
            shared.profiles.last_used = name
            self._store.write_shared(shared)
            self.conf = self._load(name, create_if_missing=self._should_create(name))

        self._config_name: str = name

    @property
    def store(self) -> ProfileStore[IaaConfig, IaaSharedSettings]:
        """底层配置 store。"""
        return self._store

    def _first_available_name(self) -> str:
        """返回第一个可用档案名，没有档案时返回默认名。"""
        configs = self._store.list()
        if configs:
            return configs[0]
        return DEFAULT_CONFIG_NAME

    def _should_create(self, name: str) -> bool:
        """判断档案不存在时是否应创建默认档案。"""
        return name == DEFAULT_CONFIG_NAME and not self._store.list()

    def _load(self, name: str, *, create_if_missing: bool) -> IaaConfig:
        """读取档案，并转译字段校验错误。

        :param name: 档案名称。
        :param create_if_missing: 档案不存在时是否创建默认档案。
        :returns: 档案对象。
        :raises FileNotFoundError: 档案不存在且不允许创建时抛出。
        :raises ProfileValidationError: 字段校验失败时抛出。
        """
        if create_if_missing:
            self._store.create(name, exist='ok')
        data = self._store.read_raw(name)
        try:
            return IaaConfig.model_validate(data)
        except ValidationError as e:
            invalid_fields, error_details = get_invalid_field_names(e)
            raise ProfileValidationError(invalid_fields, error_details) from e

    @property
    def shared(self) -> IaaSharedSettings:
        """当前共享偏好。

        总是返回 store 缓存中的最新对象：偏好页保存会替换该对象，
        若在构造时固定引用，之后 ``save()`` / ``switch_config()`` 会把过期
        对象写回磁盘，覆盖掉新保存的偏好（如界面语言）。

        :returns: 共享偏好对象。
        """
        return self._store.read_shared()

    @property
    def current_config_name(self) -> str:
        """当前档案名称。"""
        return self._config_name

    def list(self) -> list[str]:
        """列出全部档案名称。"""
        return self._store.list()

    def save(self) -> None:
        """保存当前档案与共享偏好。"""
        logger.info('Save config: %s', self._config_name)
        self._store.write(self._config_name, self.conf)
        self._store.write_shared(self.shared)

    def snapshot(self) -> IaaConfig:
        """固化当前配置为线程私有快照。

        运行链路（任务解析、hooks、ContextVar 注入）应使用快照，保证
        一次运行期间配置不漂移，且不依赖"save 整体替换 conf"这一隐式
        约定。
        """
        return self.conf.model_copy(deep=True)

    def switch_config(self, name: str) -> None:
        """切换到指定档案。

        :param name: 档案名称。
        :raises RuntimeError: 调度器正在运行时抛出。
        """
        if self._is_running():
            raise RuntimeError(ErrorRef('error.config.switch_while_running'))

        self._config_name = name
        self.conf = self._load(name, create_if_missing=False)

        shared = self.shared
        shared.profiles.last_used = name
        self._store.write_shared(shared)

    def rename(self, old_name: str, new_name: str) -> bool:
        """重命名档案。

        :param old_name: 旧名称。
        :param new_name: 新名称。
        :returns: 被重命名的档案是否为当前选中的档案。
        """
        is_current = old_name == self._config_name

        self._store.rename(old_name, new_name)

        if is_current:
            self._config_name = new_name
            self.conf.name = new_name

        shared = self.shared
        if is_current or shared.profiles.last_used == old_name:
            shared.profiles.last_used = new_name
            self._store.write_shared(shared)

        return is_current

    def create(self, name: str) -> None:
        """创建并切换到新档案。

        :param name: 档案名称。
        """
        self._store.create(name, exist='ok')
        self.switch_config(name)

    def delete(self, name: str) -> bool:
        """删除指定档案。

        :param name: 档案名称。
        :returns: 被删除的档案是否为当前选中的档案。
        :raises RuntimeError: 只剩一个档案时抛出。
        """
        configs = self._store.list()
        if len(configs) <= 1:
            raise RuntimeError(ErrorRef('error.config.keep_one_profile'))

        is_current = name == self._config_name
        self._store.remove(name, not_exist='raise')

        if not is_current:
            shared = self.shared
            if shared.profiles.last_used == name:
                shared.profiles.last_used = self._config_name
                self._store.write_shared(shared)
            return False

        next_name = self._first_available_name()
        self._config_name = next_name
        self.conf = self._load(next_name, create_if_missing=False)
        shared = self.shared
        shared.profiles.last_used = next_name
        self._store.write_shared(shared)
        return True

    def save_shared(self) -> None:
        """保存共享偏好。"""
        self._store.write_shared(self.shared)


