"""iaa 界面文案的单一入口：解析统一委托给外壳 :class:`TextResolver`。

翻译表只在 :mod:`iaa.i18n_overlay`（默认表用外壳 ``DEFAULTS``，应用文案全在 overlay）。
需要“带语言、带参数”的调用方直接 ``RESOLVER.resolve(key, language=..., **params)``；
需要跨层传递、延后渲染的文案用 ``MessageRef`` / ``ErrorRef``（见 ``iaa.progress``）。
"""

from __future__ import annotations

import locale
from functools import cache
from typing import Literal

from kotonebot.app.ui.contracts.text import TextResolver
from kotonebot.app.ui.i18n import DEFAULTS

from iaa.i18n_overlay import OVERLAY

GuiLanguage = Literal['auto', 'zh_CN', 'en_US']

DEFAULT_LANGUAGE: GuiLanguage = 'auto'
"""缺省语言；``auto`` 表示跟随系统。"""

SUPPORTED_LANGUAGES: tuple[GuiLanguage, ...] = ('auto', 'zh_CN', 'en_US')

RESOLVER = TextResolver(DEFAULTS, OVERLAY)
"""外壳文案解析器：默认表 + iaa overlay，语言显式传入时不依赖内部状态。"""


@cache
def _detect_system_language() -> GuiLanguage:
    try:
        lang, _ = locale.getdefaultlocale()
        if lang and lang.startswith('zh'):
            return 'zh_CN'
    except Exception:  # noqa: BLE001
        pass
    return 'en_US'


def normalize_language(language: str) -> str:
    """把 ``auto`` 归一成具体语言代码。"""
    if language == 'auto':
        return _detect_system_language()
    return language
