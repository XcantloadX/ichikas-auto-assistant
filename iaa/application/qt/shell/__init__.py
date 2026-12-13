"""iaa 的界面外壳接入层。

把 iaa 已有的配置、外观、调度与任务目录投影到 kotonebot 外壳的契约上。本轮只落
骨架与清单草稿：签名与契约对齐、能被构造，但还没有接到
``iaa.application.qt.index`` 的启动链路上。
"""

from .adapters import IaaAppearance, IaaConfigAdapter, IaaRunControl, IaaTaskSource
from .manifest import build_manifest

__all__ = [
    'IaaAppearance',
    'IaaConfigAdapter',
    'IaaRunControl',
    'IaaTaskSource',
    'build_manifest',
]
