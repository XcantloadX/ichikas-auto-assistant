"""iaa 的界面清单草稿。

目标形态与 kbot 对齐：总览是固定 tab；profile tab 依次是控制 / 任务 / 设置 / 日志 /
关于；偏好是普通 tab；没有帮助页。本轮是草稿——还没有接到入口，定时调度也暂不接入
（因此不声明 ``schedule_store`` / ``schedule_target``）。
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Callable

from kotonebot.app.ui import (
    ShellManifest,
    ShellPage,
    ShellTab,
    TextResolver,
)
from kotonebot.app.ui.i18n import DEFAULTS
from kotonebot.app.ui.shell import QML_DIR as _SHELL_QML_DIR

from .adapters import IaaAppearance, IaaConfigAdapter, IaaTaskSource
from iaa.i18n_overlay import OVERLAY
from iaa.utils import asset_path

if TYPE_CHECKING:
    from kotonebot.app.profile import ProfileStore
    from kotonebot.app.ui import SessionProtocol

    from iaa.config.base import IaaConfig
    from iaa.config.shared import IaaSharedSettings

SHELL_QML_DIR = _SHELL_QML_DIR
"""外壳 QML 目录：外壳独占页面（任务 / 日志 / 关于 / 偏好）位于 KotonebotUi 模块内。"""

APP_QML_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'qml')
"""iaa 自有 QML 目录：总览、控制、设置页与对话框。"""

APP_PAGES_DIR = os.path.join(APP_QML_DIR, 'pages')
"""iaa 业务页面目录。"""

PAGES_DIR = os.path.join(SHELL_QML_DIR, 'KotonebotUi', 'Pages')
"""外壳独占页面目录。"""

ICON_NAME = 'ichika.ico'
"""窗口图标在 ``iaa/assets`` 下的文件名。"""

PAGES = (
    ShellPage(
        key='overview', title_key='nav.overview',
        source=os.path.join(APP_PAGES_DIR, 'OverviewPage.qml'),
        props=('configManagerDialog',),
    ),
    ShellPage(
        key='control', title_key='nav.control',
        source=os.path.join(APP_PAGES_DIR, 'ControlPage.qml'),
        props=('runCtrl', 'progBridge'),
    ),
    ShellPage(
        key='tasks', title_key='nav.tasks',
        source=os.path.join(PAGES_DIR, 'TaskPage.qml'),
        props=('runCtrl',),
    ),
    ShellPage(
        key='settings', title_key='nav.config',
        source=os.path.join(APP_PAGES_DIR, 'SettingsPage.qml'),
        props=('formController',),
    ),
    ShellPage(
        key='logs', title_key='nav.logs',
        source=os.path.join(PAGES_DIR, 'LogPage.qml'),
        props=('logBridge',),
    ),
    ShellPage(
        key='about', title_key='nav.about',
        source=os.path.join(PAGES_DIR, 'AboutPage.qml'),
    ),
    ShellPage(
        key='preferences', title_key='nav.preferences',
        source=os.path.join(PAGES_DIR, 'PreferencesPage.qml'),
        props=('prefsController',),
    ),
)
"""iaa 的全部页面。"""

TABS = (
    ShellTab(
        key='overview', title_key='nav.overview', icon='home_20_regular',
        pages=('overview',), pinned=True,
    ),
    ShellTab(
        key='profile', icon='xbox_controller_20_regular',
        pages=('control', 'tasks', 'settings', 'logs', 'about'),
        per_profile=True,
    ),
    ShellTab(
        key='preferences', title_key='nav.preferences', icon='settings_20_regular',
        pages=('preferences',),
    ),
)
"""tab 栏：总览固定、profile tab 模板、偏好 tab。"""


def _sessions_not_wired(profile_name: str) -> 'SessionProtocol':
    """尚未接线的会话工厂。

    :param profile_name: profile 名称。
    :raises NotImplementedError: 会话装配属于后续批次。
    """
    raise NotImplementedError('iaa 的外壳会话尚未接线。')


def build_manifest(
    store: 'ProfileStore[IaaConfig, IaaSharedSettings]',
    *,
    sessions: 'Callable[[str], SessionProtocol] | None' = None,
    version: str = '',
    extra_contexts: 'dict[str, object] | None' = None,
) -> ShellManifest:
    """构造 iaa 的界面清单草稿。

    :param store: iaa 的配置 store。
    :param sessions: 按 profile 创建会话；不传则用占位实现。
    :param version: 应用版本号，用于关于页展示。
    :param extra_contexts: 额外注册给 QML 的全局对象。
    :returns: 界面清单。
    """
    appearance = IaaAppearance(store)
    manifest = ShellManifest(
        app_id='iaa',
        app_name_key='app.name',
        title_key='app.name',
        icon_path=asset_path(ICON_NAME),
        qml_root=APP_QML_DIR,
        sessions=sessions or _sessions_not_wired,
        profiles=IaaConfigAdapter(store),
        appearance=appearance,
        texts=TextResolver(DEFAULTS, OVERLAY, language=appearance.language()),
        tasks=IaaTaskSource(),
        pages=PAGES,
        tabs=TABS,
        version=version,
        languages=('zh_CN', 'en_US'),
        extra_contexts=extra_contexts if extra_contexts is not None else {},
    )
    return manifest
