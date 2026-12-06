"""iaa 配置 store 的构造。"""

from pathlib import Path

from kotonebot.app.profile import ProfileStore

from .base import IaaConfig
from .migrations import migration_chain
from .paths import profile_paths
from .shared import IaaSharedSettings


def create_store(root: str | Path | None = None) -> ProfileStore[IaaConfig, IaaSharedSettings]:
    """创建指向 iaa 配置目录的 store。

    :param root: 配置根目录；为 None 时使用 :func:`iaa.config.paths.conf_root`。
    :returns: 配置 store。
    """
    return ProfileStore(
        paths=profile_paths(root),
        profile_model=IaaConfig,
        shared_model=IaaSharedSettings,
        migration_chain=migration_chain,
    )
