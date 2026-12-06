"""iaa 的配置目录位置。"""

from pathlib import Path

from kotonebot.app.profile import ProfilePaths


def conf_root() -> Path:
    """返回配置根目录。

    相对进程工作目录解析，与日志目录保持同一基准。

    :returns: 配置根目录路径。
    """
    return Path.cwd() / 'conf'


def profile_paths(root: str | Path | None = None) -> ProfilePaths:
    """构造 iaa 的配置目录布局。

    iaa 的档案直接平铺在配置根目录下，与历史版本保持一致。

    :param root: 配置根目录；为 None 时使用 :func:`conf_root`。
    :returns: 配置目录布局。
    """
    return ProfilePaths.of(root if root is not None else conf_root(), profiles_dirname=None)
