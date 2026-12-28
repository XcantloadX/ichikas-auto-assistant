"""iaa 的界面清单。

形态与 kbot 对齐：总览是固定 tab；profile tab 依次是控制 / 任务 / 设置 / 日志 /
关于；偏好是普通 tab；没有帮助页、自更新与游戏资源管理。定时调度暂不接入，因此
不声明 ``schedule_store`` / ``schedule_target``。

页面仍是 iaa 的存量页面；页面属性名已对齐外壳注入的控制器键
（``settingsCtrl`` / ``progressCtrl``），不再经过过渡宿主。
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from kotonebot.app.ui import (
    AboutLink,
    ShellManifest,
    ShellPage,
    ShellTab,
    TextResolver,
)
from kotonebot.app.ui.i18n import DEFAULTS
from kotonebot.app.ui.qt.logging import LogRouter
from kotonebot.app.ui.shell import QML_DIR as _SHELL_QML_DIR

from iaa.application.qt.controllers.preferences_controller import PreferencesController
from iaa.i18n import normalize_language
from iaa.i18n_overlay import OVERLAY
from iaa.telemetry import is_dev
from iaa.utils import asset_path, assets_root

from .adapters import IaaAppearance, IaaConfigAdapter, IaaTaskSource
from .logging_install import ShellLogInstaller
from .session import IaaShellSession
from .ui import ShellUi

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

PAGES_DIR = os.path.join(SHELL_QML_DIR, 'KotonebotUi', 'Pages')
"""外壳独占页面目录。"""

ICON_NAME = 'ichika_256.png'
"""界面里展示的品牌图标（侧栏、关于页）：从 ``ichika.ico`` 的 256×256 帧导出的 PNG。

QML 的 ``Image`` 读 .ico 只会取其中一个尺寸的帧再放大到显示尺寸，高 DPI 下必然糊，
所以展示侧一律用这张与最大帧等尺寸的 PNG。
"""

WINDOW_ICON_NAME = 'ichika.ico'
"""窗口图标（任务栏/标题栏）：Qt 原生窗口图标支持多尺寸 ICO，直接用原文件。"""

ABOUT_IMAGE_NAME = 'marry_with_6_mikus.png'
"""关于页品牌主图：沿用 iaa 原来的关于页插画，而不是头像图标。"""

PAGES = (
    ShellPage(
        key='overview', title_key='nav.overview',
        source=os.path.join(APP_PAGES_DIR, 'OverviewPage.qml'),
        props=('configManagerDialog',),
    ),
    ShellPage(
        key='control', title_key='nav.control',
        source=os.path.join(APP_PAGES_DIR, 'ControlPage.qml'),
        props=('runCtrl', 'progressCtrl'),
    ),
    ShellPage(
        key='tasks', title_key='nav.tasks',
        source=os.path.join(PAGES_DIR, 'TaskPage.qml'),
        props=('runCtrl',),
    ),
    ShellPage(
        key='settings', title_key='nav.config',
        source=os.path.join(APP_PAGES_DIR, 'SettingsPage.qml'),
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
        source=os.path.join(PAGES_DIR, 'PreferencesPage.qml'),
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
    ui: ShellUi,
    installer: ShellLogInstaller,
    version: str = '',
    parent: object | None = None,
    extra_contexts: 'dict[str, object] | None' = None,
) -> ShellManifest:
    """构造 iaa 的界面清单。

    :param store: iaa 的配置 store。
    :param router: 外壳的日志路由；会话用它把调度器线程绑定到所属 tab 的日志桥。
    :param ui: 外壳界面出口；会话经它弹窗、取当前激活 tab 的配置。
    :param installer: 外壳日志安装器；会话用它摘掉 iaa 自己的日志处理器。
    :param version: 应用版本号，用于关于页展示。
    :param parent: 会话控制器挂靠的父对象。
    :param extra_contexts: 额外注册给 QML 的全局对象。
    :returns: 界面清单。
    """
    preferences = PreferencesController(None, store)
    appearance = IaaAppearance(store, on_language_saved=preferences.applyPersistedField)
    language = appearance.language()
    texts = TextResolver(DEFAULTS, OVERLAY, language=language)

    def sessions(profile_name: str) -> IaaShellSession:
        return IaaShellSession(profile_name, store, router, ui, installer, parent)

    def sync_task_enabled(task_id: str, enabled: bool) -> None:
        """任务开关写盘后同步当前设置页草稿，避免之后保存设置覆盖掉开关状态。"""
        settings = ui.active_controller('settings')
        apply = getattr(settings, 'applyPersistedField', None)
        if callable(apply):
            apply(f'tasks.{task_id}.enabled', enabled)

    return ShellManifest(
        app_id='iaa',
        app_name_key='app.name',
        title_key='app.name',
        icon_path=asset_path(ICON_NAME),
        window_icon_path=asset_path(WINDOW_ICON_NAME),
        qml_root=APP_QML_DIR,
        resource_root=str(assets_root()),
        sessions=sessions,
        profiles=IaaConfigAdapter(store),
        appearance=appearance,
        texts=texts,
        tasks=IaaTaskSource(texts, ui.active_config, on_enabled_saved=sync_task_enabled),
        pages=PAGES,
        tabs=TABS,
        normalize_language=normalize_language,
        about_subtitle='about.tagline',
        about_image_path=asset_path(ABOUT_IMAGE_NAME),
        about_links=(
            AboutLink(label='GitHub', href='https://github.com/XcantloadX/ichikas-auto-assistant'),
            AboutLink(label='Bilibili', href='https://space.bilibili.com/3546853903698457'),
            AboutLink(label='教程文档', label_key='about.docs', href='https://p.kdocs.cn/s/AGBH56RBAAAFS'),
            AboutLink(label='QQ 群', label_key='about.qq_group', href='https://qm.qq.com/q/Mu1SSfK1Gg'),
        ),
        splash_source=os.path.join(APP_QML_DIR, 'IaaSplash.qml'),
        version=version,
        languages=('zh_CN', 'en_US'),
        preferences_controller=preferences,
        telemetry_consent_enabled=lambda: not is_dev(),
        extra_contexts=extra_contexts if extra_contexts is not None else {},
    )
