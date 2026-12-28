"""外壳给 iaa 会话的界面出口。

清单先于 :class:`~kotonebot.app.ui.shell.Shell` 构造：入口先 ``build_manifest``，
再 ``Shell(manifest)``。会话与适配器只能拿到清单，因此这里用一个小对象承载
「Shell 构造完成后回填」的引用，入口绑定一次，会话随后经它拿 Modal / Notice、
当前文案解析器与当前激活会话的配置服务。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from kotonebot.app.ui.qt.modal import ModalController, NoticeController
    from kotonebot.app.ui.shell import Shell

    from iaa.application.service.config_service import ConfigService


class ShellUi:
    """外壳控制器集合：入口创建，``Shell`` 构造完成后绑定。"""

    def __init__(self) -> None:
        self._shell: 'Shell | None' = None
        self.suppress_validation_modal = False
        """重置后重新打开 tab 期间置 True，避免再次弹出校验失败模态框。"""

    def bind(self, shell: 'Shell') -> None:
        """绑定外壳。

        :param shell: 外壳实例；入口在 ``Shell(manifest)`` 之后调用一次。
        """
        self._shell = shell

    @property
    def bound(self) -> bool:
        """是否已绑定外壳。"""
        return self._shell is not None

    @property
    def shell(self) -> 'Shell | None':
        """已绑定的外壳；未绑定时为 None。"""
        return self._shell

    @property
    def modal(self) -> 'ModalController | None':
        """模态弹窗控制器；未绑定时为 None。"""
        return self._shell.modal if self._shell is not None else None

    @property
    def notice(self) -> 'NoticeController | None':
        """轻提示控制器；未绑定时为 None。"""
        return self._shell.notice if self._shell is not None else None

    @property
    def texts(self) -> Any:
        """外壳当前文案解析器；未绑定时为 None。"""
        return self._shell.texts if self._shell is not None else None

    def resolve(self, key: str, **params: object) -> str:
        """按当前界面语言解析文案键。

        :param key: 文案键。
        :param params: 占位符参数。
        :returns: 解析后的文案；外壳尚未绑定时返回键名。
        """
        texts = self.texts
        if texts is None:
            return key
        return str(texts.resolve(key, **params))

    def active_session(self) -> Any:
        """当前激活 tab 的 iaa 会话；当前不是 profile tab 时为 None。"""
        shell = self._shell
        if shell is None:
            return None
        tabs = shell.tabs
        entry = tabs.tab_at(tabs.activeIndex)
        if entry is None:
            return None
        return getattr(entry, 'session', None)

    def active_config(self) -> 'ConfigService | None':
        """当前激活 profile tab 的配置服务；没有对应会话时为 None。"""
        bundle = getattr(self.active_session(), 'bundle', None)
        if bundle is None:
            return None
        return getattr(bundle, 'config', None)

    def active_controller(self, key: str) -> Any:
        """当前激活会话注册的控制器；当前不是 profile tab 或没有该控制器时为 None。

        :param key: 控制器键（如 ``settings``）。
        :returns: 控制器对象或 None。
        """
        session = self.active_session()
        if session is None:
            return None
        controllers = getattr(session, 'controllers', None)
        if not callable(controllers):
            return None
        return controllers().get(key)
