"""把 ``iaa.i18n`` 的 TStr 表一次性转换成外壳文本解析器的覆盖表。

输出 ``iaa/i18n_overlay.py``：zh_CN 默认表 + en_US 覆盖表，形状对齐
``TextResolver(defaults, overlay)``。本脚本只做转换，不改 ``iaa/i18n.py``，
产物也暂不接线——接线属于把 Globals 换成 ``Tr`` 的后续批次。

用法::

    python tools/export_i18n_overlay.py [--check]

``--check`` 只校验产物是否与当前 ``iaa.i18n`` 同步，不写文件。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from iaa.i18n import _TRANSLATIONS  # noqa: E402

TARGET = ROOT / 'iaa' / 'i18n_overlay.py'

HEADER = '''"""iaa 的文案覆盖表。

由 ``tools/export_i18n_overlay.py`` 从 ``iaa.i18n`` 生成，请勿手工编辑：
改文案改 ``iaa/i18n.py``，再重跑脚本。

形状对齐外壳的 ``TextResolver(defaults, overlay)``：``ZH_CN`` 是默认表，
``EN_US`` 是同键的覆盖表，缺键时回落到默认表。
"""

from __future__ import annotations
'''

FOOTER = '''
OVERLAY: dict[str, dict[str, str]] = {'zh_CN': ZH_CN, 'en_US': EN_US}
"""语言到覆盖表的映射，可直接作为 ``TextResolver`` 的 ``overlay`` 参数。"""
'''


def _quote(value: str) -> str:
    """用单引号渲染字符串，必要时退回 repr。"""
    if "'" not in value and '\n' not in value:
        return f"'{value}'"
    return repr(value)


def _table(name: str, entries: list[tuple[str, str]], doc: str) -> str:
    lines = [f'{name}: dict[str, str] = {{']
    for key, value in entries:
        lines.append(f'    {_quote(key)}: {_quote(value)},')
    lines.append('}')
    lines.append(f'"""{doc}"""')
    return '\n'.join(lines)


def render() -> str:
    """生成整个产物的文本。"""
    zh: list[tuple[str, str]] = []
    en: list[tuple[str, str]] = []
    for key, item in _TRANSLATIONS.items():
        zh.append((key, item.zh_CN))
        en.append((key, item.en_US))

    parts = [
        HEADER,
        '',
        _table('ZH_CN', zh, f'中文文案，共 {len(zh)} 条。'),
        '',
        _table('EN_US', en, f'英文文案，共 {len(en)} 条覆盖中文默认表。'),
        FOOTER,
    ]
    return '\n'.join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description='导出 iaa 的文案覆盖表')
    parser.add_argument('--check', action='store_true', help='只校验产物是否最新')
    args = parser.parse_args()

    text = render()
    if args.check:
        current = TARGET.read_text(encoding='utf-8') if TARGET.exists() else ''
        if current != text:
            print(f'{TARGET} 与 iaa.i18n 不同步，请重跑脚本。', file=sys.stderr)
            return 1
        print(f'{TARGET} 已是最新（{len(_TRANSLATIONS)} 键）。')
        return 0

    TARGET.write_text(text, encoding='utf-8')
    print(f'已写入 {TARGET}（{len(_TRANSLATIONS)} 键，zh_CN + en_US 两张表）。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
