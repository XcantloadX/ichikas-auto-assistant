"""iaa 的共享偏好模型。"""

from kotonebot.app.profile import SharedSettings

SHARED_VERSION = 2
"""共享偏好的当前版本。"""


class IaaSharedSettings(SharedSettings):
    """iaa 的共享偏好。

    公共分节（档案列表、界面、遥测、通知、热键）由 kotonebot 提供，
    iaa 目前没有额外分节。
    """

    version: int = SHARED_VERSION
