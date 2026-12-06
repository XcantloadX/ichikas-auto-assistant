"""配置档案根模型。"""

from kotonebot.app.profile import Profile

from .schemas import (
    DeviceConfig,
    DeveloperConfig,
    GameConfig,
    SchedulerConfig,
    TasksConfig,
)

CONFIG_VERSION_CODE = 6
"""档案 schema 的当前版本。"""


class IaaConfig(Profile):
    """iaa 的配置档案。"""

    version: int = CONFIG_VERSION_CODE
    name: str
    device: DeviceConfig = DeviceConfig()
    """设备配置。"""
    game: GameConfig = GameConfig()
    """游戏配置。"""
    developer: DeveloperConfig = DeveloperConfig()
    """开发者选项。"""
    scheduler: SchedulerConfig = SchedulerConfig()
    """调度器配置。"""
    tasks: TasksConfig = TasksConfig()
    """任务配置。"""
