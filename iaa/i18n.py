"""iaa 界面文案的单一入口：解析统一委托给外壳 :class:`TextResolver`。

翻译表只在 :mod:`iaa.i18n_overlay`（默认表用外壳 ``DEFAULTS``，应用文案全在 overlay）。
需要“带语言、带参数”的调用方直接 ``RESOLVER.resolve(key, language=..., **params)``；
需要跨层传递、延后渲染的文案用 ``MessageRef`` / ``ErrorRef``（见 ``iaa.progress``）。
"""

from __future__ import annotations

import locale
from functools import cache
from typing import Literal

from kotonebot.app.progress import ErrorRef, MessageRef
from kotonebot.app.ui.contracts.text import TextResolver
from kotonebot.app.ui.i18n import DEFAULTS

from iaa.i18n_overlay import OVERLAY

GuiLanguage = Literal['auto', 'zh_CN', 'en_US']

DEFAULT_LANGUAGE: GuiLanguage = 'auto'
"""缺省语言；``auto`` 表示跟随系统。"""

SUPPORTED_LANGUAGES: tuple[GuiLanguage, ...] = ('auto', 'zh_CN', 'en_US')

NO_IMPLICIT_LANGUAGE = ''
"""``RESOLVER`` 的占位语言：任何显式语言都不会等于它。"""


class ExplicitLanguageResolver(TextResolver):
    """不带自己语言状态的解析器：不显式给 ``language`` 就拒绝解析。

    界面语言由外壳 ``TextResolver`` 持有，iaa 只借用同一份翻译表；若这里也留一份
    语言状态，两处就会各自漂移（切语言时其中一处不更新）。
    """

    def resolve(self, key: str, language: str | None = None, **params: object) -> str:
        """解析一个键；``language`` 为必填。

        :param key: 文案键。
        :param language: 目标语言，不接受 ``None``。
        :param params: 代入占位符的参数。
        :returns: 解析后的文案。
        :raises RuntimeError: 未传语言时抛出。
        """
        if language is None or not language:
            raise RuntimeError(f'文案键 {key} 必须显式传入 language；RESOLVER 不持有语言状态。')
        return super().resolve(key, language, **params)

    def resolve_ref(
        self, value: MessageRef | ErrorRef | str, language: str | None = None
    ) -> str:
        """渲染消息引用；``language`` 为必填。

        :param value: 消息引用或纯文本。
        :param language: 目标语言，不接受 ``None``；纯文本无需语言，直接返回。
        :returns: 渲染后的文案。
        :raises RuntimeError: 未传语言时抛出。
        """
        if isinstance(value, str):
            return value
        if language is None or not language:
            raise RuntimeError('渲染消息引用必须显式传入 language；RESOLVER 不持有语言状态。')
        return super().resolve_ref(value, language)


RESOLVER = ExplicitLanguageResolver(DEFAULTS, OVERLAY, language=NO_IMPLICIT_LANGUAGE)
"""外壳文案解析器：默认表 + iaa overlay，语言必须显式传入，不依赖内部状态。"""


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
