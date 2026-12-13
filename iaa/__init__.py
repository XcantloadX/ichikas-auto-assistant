from importlib.metadata import PackageNotFoundError, version

DISTRIBUTION_NAME = 'ichikas-auto-assistant'


def app_version() -> str:
    """已安装分发包的版本号。

    版本号由构建期从 git tag 推导并写进包元数据，运行期直接读元数据，
    因此源码树内直接运行（未经 pip 安装）时取不到，返回 ``(source code)``。
    """
    try:
        return version(DISTRIBUTION_NAME)
    except PackageNotFoundError:
        return '(source code)'


__all__ = ['app_version']
