"""iaa 的外壳入口。

外壳（``kotonebot.app.ui``）负责窗口、tab、日志与遥测同意，iaa 只提供配置、任务与
页面。老入口仍留在 :mod:`iaa.application.qt.index`，需要回退时改 ``launch_desktop``
的导入即可。
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

from kotonebot.app.profile import get_deferred_messages
from kotonebot.app.ui import BootStage, Shell
from kotonebot.app.ui.qt.logging import LogBridge, LogRouter
from kotonebot.app.ui.qt.modal import ModalButton

from iaa import app_version
from iaa.application.qt.controllers.global_hotkey_controller import GlobalHotkeyController
from iaa.config.store import create_store
from iaa.telemetry import is_pending, setup as setup_telemetry
from iaa.utils import asset_path

from .shell.compat import IaaShellTabManager
from .shell.logging_install import ShellLogInstaller
from .shell.manifest import build_manifest
from .shell.ui import ShellUi

logger = logging.getLogger(__name__)

"""存量页面依赖的 QML 模块：``TabManager`` 由 ``shell.compat`` 的垫片提供。"""


def _apply_color_scheme(app: QApplication, color_scheme: str) -> None:
    """把配色偏好写进 Qt 的样式提示。

    :param app: 应用实例。
    :param color_scheme: ``auto``/``light``/``dark``。
    """
    if color_scheme not in ('auto', 'light', 'dark'):
        return
    style_hints = app.styleHints()
    unset_color_scheme = getattr(style_hints, 'unsetColorScheme', None)
    set_color_scheme = getattr(style_hints, 'setColorScheme', None)
    if not callable(set_color_scheme) and not callable(unset_color_scheme):
        return
    # 切方案前清掉旧调色板，主题色随后重新应用。
    app.setPalette(QPalette())
    if color_scheme == 'auto':
        if callable(unset_color_scheme):
            unset_color_scheme()
        elif callable(set_color_scheme):
            set_color_scheme(Qt.ColorScheme.Unknown)
    elif color_scheme == 'light':
        if callable(set_color_scheme):
            set_color_scheme(Qt.ColorScheme.Light)
    else:
        if callable(set_color_scheme):
            set_color_scheme(Qt.ColorScheme.Dark)
    app.setPalette(QPalette())


def _apply_theme_color(app: QApplication, color_value: str | None) -> None:
    """把主题色写进调色板的强调色。

    :param app: 应用实例。
    :param color_value: 颜色字符串，空值表示跟随主题。
    """
    palette = QPalette()
    if color_value:
        color = QColor(color_value)
        if color.isValid():
            palette.setColor(QPalette.ColorRole.Highlight, color)
            accent_role = getattr(QPalette.ColorRole, 'Accent', None)
            if accent_role is not None:
                palette.setColor(accent_role, color)
    app.setPalette(palette)


def _app_font() -> QFont:
    """按平台选择界面字体。

    :returns: 应用默认字体。
    """
    if sys.platform == 'win32':
        return QFont('Microsoft YaHei UI', 9)
    if sys.platform == 'darwin':
        return QFont('PingFang SC', 13)
    return QFont('Noto Sans CJK SC', 10)


def _restore_tabs(store, tabs) -> None:
    """按共享偏好恢复上次打开的 tab。"""
    shared = store.read_shared()
    names = [name for name in (shared.profiles.open_tabs or []) if name in set(store.list())]
    if not names:
        available = store.list()
        if not available:
            return
        last_used = shared.profiles.last_used
        names = [last_used if last_used in available else available[0]]
    tabs.restore(names, shared.profiles.last_used)


def _save_tabs(store, tabs) -> None:
    """把当前打开的 tab 写回共享偏好。"""
    try:
        shared = store.read_shared()
        opened = tabs.open_profiles()
        shared.profiles.open_tabs = opened
        shared.profiles.last_used = tabs.activeProfile or (opened[-1] if opened else None)
        store.write_shared(shared)
    except Exception:  # noqa: BLE001
        logger.exception('保存 tab 列表失败')


def _sync_telemetry(store) -> None:
    """按当前配置同步遥测初始化状态（首启同意写入后需要重新初始化）。"""
    try:
        setup_telemetry(store)
    except Exception:  # noqa: BLE001
        logger.exception('遥测初始化失败')


def main() -> None:
    """启动外壳并装载 iaa 的页面与控制器。"""
    os.environ.setdefault('QSG_RHI_BACKEND', 'opengl')
    # Mica/Acrylic 需要窗口带 alpha 缓冲；必须在创建窗口前设置。
    QQuickWindow.setDefaultAlphaBuffer(True)
    QQuickStyle.setStyle('FluentWinUI3')

    app = QApplication(sys.argv)
    app.setApplicationName('iaa')
    icon_path = Path(asset_path('ichika.ico'))
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    app.setFont(_app_font())

    store = create_store()
    shared = store.read_shared()
    _apply_color_scheme(app, shared.interface.color_scheme)
    _apply_theme_color(app, shared.interface.theme_color)

    router = LogRouter()
    installer = ShellLogInstaller(router)
    installer.install()
    startup_bridge = LogBridge()
    """启动期日志的落点：第一个 tab 激活前，``default_bridge`` 指向它。"""
    router.default_bridge = startup_bridge
    ui = ShellUi()
    """会话与适配器读取外壳控制器（Modal / Notice / 当前配置）的出口。"""

    manifest = build_manifest(
        store, router=router, ui=ui, installer=installer, version=app_version()
    )
    shell = Shell(manifest, router)
    # 会话与适配器只能拿到清单，外壳控制器在这里回填给它们。
    ui.bind(shell)
    # 任务名走文案键，切语言后让任务页重新取一次。
    shell.languageChanged.connect(shell.tasks.refresh)
    # 任务启用状态取自当前激活档案；切换/关闭 tab 后让任务页重新取一次。
    shell.tabs.activeTabChanged.connect(shell.tasks.refresh)
    _show_migration_modal(shell)

    tabs_bridge = IaaShellTabManager(shell.tabs)
    # 外壳自己也把 TabRegistry 以 ``TabManager`` 名字注入 QML；iaa 的垫片改用
    # ``IaaTabManager`` 这个名字，避免与外壳的同名对象互相遮蔽。
    manifest.extra_contexts['IaaTabManager'] = tabs_bridge

    prefs = manifest.preferences_controller
    hotkeys = GlobalHotkeyController(tabs_bridge, prefs, shell)  # type: ignore[arg-type]
    prefs.configChanged.connect(lambda: _on_config_changed(app, store, shell))  # type: ignore[attr-defined]
    # 偏好草稿保存后若语言有变，同步到外壳（QML 选择语言走 Shell.setLanguage，
    # 程序化写草稿再 save 的路径需要这条接线）。
    prefs.languageChanged.connect(shell.setLanguage)  # type: ignore[attr-defined]

    def _flush_startup_logs() -> None:
        """把启动期缓冲的日志补进第一个接管 default_bridge 的 tab（只补一次）。"""
        target = router.default_bridge
        if target is None or target is startup_bridge:
            return
        for entry in startup_bridge.bufferedEntries():
            target.write_text(entry.get('text', ''), entry.get('stream', 'normal'))
        shell.tabs.tabsChanged.disconnect(_flush_startup_logs)

    shell.tabs.tabsChanged.connect(_flush_startup_logs)

    shell.add_boot_stage(
        BootStage(
            key='restoreTabs',
            title_key='boot.restoring',
            run=lambda: _restore_tabs(store, shell.tabs),
        )
    )
    save_timer = QTimer(shell)
    """tab 列表防抖：连续开/关 tab 只写一次共享偏好。"""
    save_timer.setSingleShot(True)
    save_timer.setInterval(400)
    save_timer.timeout.connect(lambda: _save_tabs(store, shell.tabs))
    shell.tabs.tabsChanged.connect(lambda: save_timer.start())
    telemetry_ready = {'done': False}

    def _on_shell_changed() -> None:
        """用户答完遥测同意后（三项不再是 None）初始化一次上报。"""
        if telemetry_ready['done'] or is_pending(store):
            return
        telemetry_ready['done'] = True
        _sync_telemetry(store)

    shell.changed.connect(_on_shell_changed)
    _sync_telemetry(store)

    logger.info('启动 iaa 外壳界面。')
    try:
        exit_code = shell.run()
    finally:
        if save_timer.isActive():
            save_timer.stop()
            _save_tabs(store, shell.tabs)
        hotkeys.shutdown()
        installer.uninstall()
    raise SystemExit(exit_code)


def _show_migration_modal(shell: Shell) -> None:
    """把配置迁移遗留提示改成外壳 ``ModalController`` 的富文本弹窗。"""
    messages = get_deferred_messages()
    if not messages:
        return

    html = [shell.texts.resolve('modal.migration.content_title', version=app_version()), '<ol>']
    for message in messages:
        if message.old_version and message.new_version:
            html.append(
                f'<li>v{message.old_version} → v{message.new_version} {message.text}</li>'
            )
        else:
            html.append(f'<li>{message.text}</li>')
    html.append('</ol>')

    shell.modal.show(
        shell.texts.resolve('modal.migration.title'),
        ''.join(html),
        buttons=[ModalButton(shell.texts.resolve('common.ok'), 'ok', highlighted=True)],
        rich_text=True,
        width=520,
    )


def _on_config_changed(app: QApplication, store, shell: Shell) -> None:
    """偏好保存后重新应用外观。

    :param app: 应用实例。
    :param store: 配置 store。
    :param shell: 外壳。
    """
    interface = store.read_shared().interface
    _apply_color_scheme(app, interface.color_scheme)
    _apply_theme_color(app, interface.theme_color)
    shell.appearance.refresh()
    if shell.window is not None:
        # WindowBridge 的样式只在构造时取一次；外壳暂无公开设值入口，
        # 这里直接改内部字段后重新应用，等外壳补上设值入口再改回来。
        shell.window_bridge._style = interface.window_style  # noqa: SLF001
        shell.window_bridge.apply(int(shell.window.winId()))
