"""损坏配置的字段级修复。"""

from kotonebot.app.profile import ProfileStore

from .base import IaaConfig
from .schemas import (
    DeviceConfig,
    DeveloperConfig,
    GameConfig,
    SchedulerConfig,
    TasksConfig,
)
from .shared import IaaSharedSettings


def reset_invalid_fields(
    store: ProfileStore[IaaConfig, IaaSharedSettings],
    name: str,
    invalid_fields: list[str],
) -> IaaConfig:
    """把指定档案中校验失败的顶层字段重置为默认值。

    未列入 ``invalid_fields`` 的字段原样保留，避免连带丢掉用户其它设置。

    :param store: 配置 store。
    :param name: 档案名称。
    :param invalid_fields: 需要重置的顶层字段名。
    :returns: 修复后的档案对象。
    """
    data = store.read_raw(name)
    default = IaaConfig.model_construct(
        name=data.get('name', name),
        device=DeviceConfig(),
        game=GameConfig(),
        developer=DeveloperConfig(),
        scheduler=SchedulerConfig(),
        tasks=TasksConfig(),
    )
    default_dict = default.model_dump()

    for field in invalid_fields:
        if field in default_dict:
            data[field] = default_dict[field]

    store.write_raw(name, data)
    return IaaConfig.model_validate(data)
