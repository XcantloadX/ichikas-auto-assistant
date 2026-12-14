from __future__ import annotations

from typing import Any, Literal

from kotonebot.app.progress import MessageRef

from iaa.definitions.enums import (
    ChallengeLiveAward,
    GameCharacter,
    LinkAccountOptions,
    ShopItem,
)
from iaa.definitions.consts import ServerName


def _literal(zh: str, en: str) -> MessageRef:
    """双语字面量标签：不占文案键，渲染时按界面语言取 zh/en。"""
    return MessageRef('literal', {'zh_CN': zh, 'en_US': en})


LIFECYCLE_TYPE_DISPLAY_MAP: dict[str, MessageRef] = {
    'mumu_v5': _literal('MuMu 12 (v5)', 'MuMu 12 (v5)'),
    'mumu': _literal('MuMu 12 (v4)', 'MuMu 12 (v4)'),
    'avd': _literal('AVD', 'AVD'),
    'custom': MessageRef('settings.option.lifecycle.custom'),
    'none': MessageRef('settings.option.lifecycle.none'),
    'playcover': _literal('PlayCover', 'PlayCover'),
}

CONNECTION_TYPE_DISPLAY_MAP: dict[str, MessageRef] = {
    'usb': _literal('USB', 'USB'),
    'tcp': MessageRef('settings.option.connection.tcp'),
}

SERVER_DISPLAY_MAP: dict[ServerName, MessageRef] = {
    'jp': MessageRef('settings.option.server.jp'),
    'tw': MessageRef('settings.option.server.tw'),
    'cn': MessageRef('settings.option.server.cn'),
    'en': MessageRef('settings.option.server.en'),
}

LINK_DISPLAY_MAP: dict[LinkAccountOptions, MessageRef] = {
    'no': MessageRef('settings.option.link.no'),
    'google': MessageRef('settings.option.link.google'),
    'google_play': _literal('Google Play', 'Google Play'),
}

CONTROL_IMPL_DISPLAY_MAP: dict[
    Literal['auto', 'nemu_ipc', 'scrcpy', 'qemu_grpc', 'playcover'], MessageRef
] = {
    'auto': _literal('自动', 'Auto'),
    'nemu_ipc': _literal('Nemu IPC', 'Nemu IPC'),
    'scrcpy': _literal('Scrcpy', 'Scrcpy'),
    'qemu_grpc': _literal('QEMU gRPC', 'QEMU gRPC'),
    'playcover': _literal('PlayCover', 'PlayCover'),
}

DEFAULT_MUMU_INSTANCE_LABEL = '默认'
CHALLENGE_CHARACTER_GROUPS: list[tuple[str, list[GameCharacter]]] = [
    (
        'VIRTUAL SINGER',
        [
            GameCharacter.Miku,
            GameCharacter.Rin,
            GameCharacter.Len,
            GameCharacter.Luka,
            GameCharacter.Meiko,
            GameCharacter.Kaito,
        ],
    ),
    (
        'Leo/need',
        [GameCharacter.Ichika, GameCharacter.Saki, GameCharacter.Honami, GameCharacter.Shiho],
    ),
    (
        'MORE MORE JUMP!',
        [GameCharacter.Minori, GameCharacter.Haruka, GameCharacter.Airi, GameCharacter.Shizuku],
    ),
    (
        'Vivid BAD SQUAD',
        [GameCharacter.Kohane, GameCharacter.An, GameCharacter.Akito, GameCharacter.Toya],
    ),
    (
        'ワンダーランズ×ショウタイム',
        [GameCharacter.Tsukasa, GameCharacter.Emu, GameCharacter.Nene, GameCharacter.Rui],
    ),
    (
        '25時、ナイトコードで。',
        [GameCharacter.Kanade, GameCharacter.Mafuyu, GameCharacter.Ena, GameCharacter.Mizuki],
    ),
]


def _character_label(character: GameCharacter) -> MessageRef:
    return _literal(
        f'{character.last_name_cn}{character.first_name_cn}',
        f'{character.first_name_en} {character.last_name_en}'.strip(),
    )


def challenge_character_groups_for_ui() -> list[dict[str, object]]:
    return [
        {
            'group': group_name,
            'options': [
                {
                    'value': character.value,
                    'label': _character_label(character),
                    'image': f'chibi/{character.value}.png',
                }
                for character in characters
            ],
        }
        for group_name, characters in CHALLENGE_CHARACTER_GROUPS
    ]


def challenge_characters_for_ui() -> list[dict[str, Any]]:
    all_characters = []
    for _, characters in CHALLENGE_CHARACTER_GROUPS:
        for character in characters:
            all_characters.append({
                'value': character.value,
                'label': _character_label(character),
            })
    return all_characters


_CHALLENGE_AWARD_IMAGES: dict[ChallengeLiveAward, str] = {
    ChallengeLiveAward.Crystal: 'game_items/Jewel.png',
    ChallengeLiveAward.MusicCard: 'game_items/Song_card.png',
    ChallengeLiveAward.MiracleGem: 'game_items/Miracle_gem.png',
    ChallengeLiveAward.MagicCloth: 'game_items/Magic_cloth.png',
    ChallengeLiveAward.Coin: 'game_items/Coin.png',
    ChallengeLiveAward.IntermediatePracticeScore: 'game_items/Practice_score_(intermediate).png',
}


_CHALLENGE_AWARD_LABELS_CN: dict[ChallengeLiveAward, str] = {
    ChallengeLiveAward.Crystal: '水晶',
    ChallengeLiveAward.MusicCard: '音乐卡',
    ChallengeLiveAward.MiracleGem: '奇迹晶石',
    ChallengeLiveAward.MagicCloth: '魔法之布',
    ChallengeLiveAward.Coin: '硬币',
    ChallengeLiveAward.IntermediatePracticeScore: '中级练习乐谱',
}

_CHALLENGE_AWARD_LABELS_EN: dict[ChallengeLiveAward, str] = {
    ChallengeLiveAward.Crystal: 'Crystals',
    ChallengeLiveAward.MusicCard: 'Music Card',
    ChallengeLiveAward.MiracleGem: 'Miracle Gem',
    ChallengeLiveAward.MagicCloth: 'Magic Cloth',
    ChallengeLiveAward.Coin: 'Coins',
    ChallengeLiveAward.IntermediatePracticeScore: 'Practice Score (Intermediate)',
}


def challenge_awards_for_ui() -> list[dict[str, Any]]:
    return [
        {
            'value': award.value,
            'label': _literal(
                _CHALLENGE_AWARD_LABELS_CN.get(award, award.value),
                _CHALLENGE_AWARD_LABELS_EN.get(award, award.value),
            ),
            'image': _CHALLENGE_AWARD_IMAGES.get(award, ''),
        }
        for award in ChallengeLiveAward
    ]


# 商店道具的 UI 显示名（英文译名）。zh 侧直接复用 ShopItem 的简中名（item.cn），
# 枚举里的 jp/cn/tw 是游戏内名称（供 OCR 匹配），与界面显示语言无关。
_SHOP_ITEM_LABELS_EN: dict[str, str] = {
    '2star_event_card': '★2 Member Card',
    '3star_event_card': '★3 Member Card',
    'cover_card_voucher': 'Vocal Card Exchange Ticket',
    'crystal': 'Crystals',
    'wish_piece': 'Wish Fragments',
    'bonus_energy_drink_s': 'Live Bonus Drink (S)',
    'stamp_voucher': 'Stamp Exchange Ticket',
    'practice_score_intermediate': 'Practice Score (Intermediate)',
    'music_card': 'Music Card',
    'miracle_gem': 'Miracle Gem',
    'magic_cloth': 'Magic Cloth',
    'magic_thread': 'Magic Thread',
    'magical_seed': 'Magical Seed',
    'wish_drop': 'Wish Drops',
    'skill_up_score_intermediate': 'Skill Up Score (Intermediate)',
    'coin_100000': 'Coins ×100000',
    'coin_1': 'Coins ×1',
}


def shop_items_for_ui() -> list[dict[str, Any]]:
    """商店道具选项，label 为跟随界面语言的 MessageRef。"""
    return [
        {
            'value': item.value,
            'label': _literal(item.cn, _SHOP_ITEM_LABELS_EN.get(item.value, item.value)),
        }
        for item in ShopItem
    ]


