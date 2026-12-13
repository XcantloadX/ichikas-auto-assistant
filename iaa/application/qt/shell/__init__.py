"""iaa 的界面外壳接入层。

把 iaa 已有的配置、外观、调度与任务目录投影到 kotonebot 外壳的契约上：适配器负责
契约投影，:class:`IaaShellSession` 负责按 tab 装配服务与控制器，``manifest`` 声明页面
与 tab，``compat`` 给尚未重写的旧页面提供 ``IaaApp`` 单例垫片。
"""

from .adapters import IaaAppearance, IaaConfigAdapter, IaaRunControl, IaaTaskSource
from .compat import IaaSchedulePlaceholder, IaaShellApp, IaaShellTabManager
from .logging_install import ShellLogInstaller
from .manifest import build_manifest
from .session import IaaShellSession

__all__ = [
    'IaaAppearance',
    'IaaConfigAdapter',
    'IaaRunControl',
    'IaaSchedulePlaceholder',
    'IaaShellApp',
    'IaaShellSession',
    'IaaShellTabManager',
    'IaaTaskSource',
    'ShellLogInstaller',
    'build_manifest',
]
