"""iaa 的界面清单。

形态与 kbot 对齐：总览是固定 tab；profile tab 依次是控制 / 任务 / 设置 / 日志 /
关于；偏好是普通 tab；没有帮助页、自更新与游戏资源管理。定时调度暂不接入，因此
不声明 ``schedule_store`` / ``schedule_target``。

页面仍是 iaa 的存量页面，``qml/hosts`` 里的宿主负责把外壳注入的控制器键
（``settingsCtrl`` / ``progressCtrl``）翻译成旧页面读的名字。
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from kotonebot.app.ui import (
    ShellManifest,
    ShellPage,
    ShellTab,
    TextResolver,
)
from kotonebot.app.ui.i18n import DEFAULTS
from kotonebot.app.ui.qt.logging import LogRouter
from kotonebot.app.ui.shell import QML_DIR as _SHELL_QML_DIR

from iaa.application.qt.controllers.preferences_controller import PreferencesController
from iaa.i18n import translate
from iaa.i18n_overlay import OVERLAY
from iaa.telemetry import is_dev
from iaa.utils import asset_path

from .adapters import IaaAppearance, IaaConfigAdapter, IaaTaskSource
from .session import IaaShellSession

if TYPE_CHECKING:
    from kotonebot.app.profile import ProfileStore

    from iaa.config.base import IaaConfig
    from iaa.config.shared import IaaSharedSettings

SHELL_QML_DIR = _SHELL_QML_DIR
"""外壳 QML 目录：外壳独占页面（任务 / 日志 / 关于）位于 KotonebotUi 模块内。"""

APP_QML_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'qml')
"""iaa 自有 QML 目录：总览、业务页面、宿主与对话框。"""

APP_PAGES_DIR = os.path.join(APP_QML_DIR, 'pages')
"""iaa 业务页面目录。"""

HOSTS_DIR = os.path.join(APP_QML_DIR, 'hosts')
"""过渡期宿主目录：把外壳注入的控制器键映射到旧页面的属性名。"""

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
        source=os.path.join(HOSTS_DIR, 'ControlPageHost.qml'),
        props=('runCtrl', 'progressCtrl'),
    ),
    ShellPage(
        key='tasks', title_key='nav.tasks',
        source=os.path.join(PAGES_DIR, 'TaskPage.qml'),
        props=('runCtrl',),
    ),
    ShellPage(
        key='settings', title_key='nav.config',
        source=os.path.join(HOSTS_DIR, 'SettingsPageHost.qml'),
        props=('settingsCtrl',),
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
        source=os.path.join(HOSTS_DIR, 'PreferencesPageHost.qml'),
        props=('prefsCtrl',),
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


def build_manifest(
    store: 'ProfileStore[IaaConfig, IaaSharedSettings]',
    *,
    router: LogRouter,
    version: str = '',
    parent: object | None = None,
    extra_contexts: 'dict[str, object] | None' = None,
) -> ShellManifest:
    """构造 iaa 的界面清单。

    :param store: iaa 的配置 store。
    :param router: 外壳的日志路由；会话用它把调度器线程绑定到所属 tab 的日志桥。
    :param version: 应用版本号，用于关于页展示。
    :param parent: 会话控制器挂靠的父对象。
    :param extra_contexts: 额外注册给 QML 的全局对象。
    :returns: 界面清单。
    """
    appearance = IaaAppearance(store)
    language = appearance.language()

    def sessions(profile_name: str) -> IaaShellSession:
        return IaaShellSession(profile_name, store, router, parent)  # type: ignore[arg-type]

    return ShellManifest(
        app_id='iaa',
        app_name_key='app.name',
        title_key='app.name',
        icon_path=asset_path(ICON_NAME),
        qml_root=APP_QML_DIR,
        sessions=sessions,
        profiles=IaaConfigAdapter(store),
        appearance=appearance,
        texts=TextResolver(DEFAULTS, OVERLAY, language=language),
        tasks=IaaTaskSource(),
        pages=PAGES,
        tabs=TABS,
        about_subtitle=translate(language, 'about.tagline'),
        version=version,
        languages=('zh_CN', 'en_US'),
        preferences_controller=PreferencesController(None, store),
        telemetry_consent_enabled=lambda: not is_dev(),
        extra_contexts=extra_contexts if extra_contexts is not None else {},
    )
