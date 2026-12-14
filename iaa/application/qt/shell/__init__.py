"""iaa 的界面外壳接入层。

把 iaa 已有的配置、外观、调度与任务目录投影到 kotonebot 外壳的契约上：适配器负责
契约投影，:class:`IaaShellSession` 负责按 tab 装配服务与控制器，``manifest`` 声明页面
与 tab，``compat`` 把外壳的 tab 注册表按 iaa 的命名投影给存量页面。
"""

from .adapters import IaaAppearance, IaaConfigAdapter, IaaRunControl, IaaTaskSource
from .compat import IaaShellTabManager
from .logging_install import ShellLogInstaller
from .manifest import build_manifest
from .session import IaaShellSession

__all__ = [
    'IaaAppearance',
    'IaaConfigAdapter',
    'IaaRunControl',
    'IaaShellSession',
    'IaaShellTabManager',
    'IaaTaskSource',
    'ShellLogInstaller',
    'build_manifest',
]
