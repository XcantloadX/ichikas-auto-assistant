"""iaa 任务目录。任务集合由此处显式注册，装饰器只提供元信息。"""

from kotonebot.app import TaskCatalog, TaskSpec
from kotonebot.errors import TaskNotFoundError

from .cm import cm
from .live import challenge_live, solo_live
from .start_game import start_game
from .story.activity_story import activity_story
from .story.main_story import farm_story
from .gift import gift
from .area_convos import area_convos
from .live.auto_live import auto_live
from .mission_rewards import collect_mission_rewards
from .event_shop import event_shop
from ._dump_item import _dump_item
from ._dump_sekai_home import _dump_sekai_home


def _config_enabled(task_id: str):
    """按 tasks 配置字段生成启用判断。"""
    return lambda config: config.tasks.is_enabled(task_id)


def _build_catalog() -> TaskCatalog:
    """按声明顺序构建任务目录。"""
    catalog = TaskCatalog()
    entries: tuple[TaskSpec, ...] = (
        TaskSpec('start_game', '启动游戏', '', start_game, _config_enabled('start_game')),
        TaskSpec('cm', '自动 CM', '', cm, _config_enabled('cm')),
        TaskSpec('solo_live', '单人演出', '', solo_live, _config_enabled('solo_live')),
        TaskSpec('challenge_live', '挑战演出', '', challenge_live, _config_enabled('challenge_live')),
        TaskSpec('activity_story', '活动剧情', '', activity_story, _config_enabled('activity_story')),
        TaskSpec('gift', '领取礼物', '', gift, _config_enabled('gift')),
        TaskSpec('area_convos', '区域对话', '', area_convos, _config_enabled('area_convos')),
        TaskSpec('event_shop', '活动商店', '', event_shop, _config_enabled('event_shop')),
        TaskSpec('_dump_item', '保存 ListView Item Icon', '', _dump_item),
        TaskSpec(
            '_dump_sekai_home', 'dump 烤森', '', _dump_sekai_home,
            enabled=lambda config: config.developer.dump_sekai_home_enabled,
        ),
        TaskSpec(
            'mission_rewards', '任务奖励', '', collect_mission_rewards,
            enabled=_config_enabled('mission_rewards'),
        ),
        TaskSpec('main_story', '刷主线剧情', '', farm_story, manual=True),
        TaskSpec('auto_live', '自动演出', '', auto_live, manual=True),
    )
    for spec in entries:
        catalog.register(spec)
    return catalog


TASK_CATALOG = _build_catalog()
"""iaa 任务目录，按 id 索引。"""


def name_from_id(task_id: str) -> str:
    """根据任务 id 返回展示名。未知 id 返回原值。"""
    try:
        return TASK_CATALOG.get(task_id).name
    except TaskNotFoundError:
        return task_id
