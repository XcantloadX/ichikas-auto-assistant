from typing import Any, Callable, Literal, TypeVar
from typing_extensions import assert_never
from pydantic import BaseModel, ConfigDict

from kotonebot import logging
from kotonebot.core import AnyOf, Prefab
from kotonebot import device, Loop, action, sleep, color, ocr

from .. import R
from ..common import at_home, go_home
from iaa.context import conf, server, task_reporter, keyboard
from kotonebot.app.progress import MessageRef

from iaa.i18n import RESOLVER
from ._select_song import next_song
from ._scene import at_song_select
from .auto_live_constants import AP_KEEP_UNCHANGED, LEGACY_AP_KEEP, LEGACY_SONG_KEEP
from .auto_live_core import RhythmGameAnalyzer
from iaa.definitions.enums import ChallengeLiveAward, GameCharacter

logger = logging.getLogger(__name__)
LiveMode = Literal['all'] | Literal['once'] | Literal['script'] | int | None
SoloPlayMode = Literal['game_auto', 'script_auto']
SongChoiceMode = Literal['current', 'specified', 'random']
LoopSongMode = Literal['list_next', 'random']
ApMultiplier = int | Literal['maximum'] | None
PrefabClass = TypeVar('PrefabClass', bound=Prefab)
ChallengeCharacterPrefab = tuple[PrefabClass, PrefabClass | None]


class LivePlan(BaseModel):
    model_config = ConfigDict(frozen=True)
    
    play_mode: SoloPlayMode = 'game_auto'
    debug_enabled: bool = False
    ap_multiplier: ApMultiplier = None
    auto_set_unit: bool = False
    latency_compensation_ms: int = 0
    """延迟补偿（毫秒）。脚本自动演出时按 OpenSekai 公式换算为像素后提前按下，链路延迟越大调越大。"""


class OncePlan(LivePlan):
    song_select_mode: SongChoiceMode = 'current'
    song_name: str | None = None


class SingleLoopPlan(LivePlan):
    loop_count: int | None = None
    song_select_mode: SongChoiceMode = 'current'
    song_name: str | None = None


class ListLoopPlan(LivePlan):
    loop_count: int | None = None
    loop_song_mode: LoopSongMode = 'list_next'


CHARACTER_PREFABS: dict[GameCharacter, ChallengeCharacterPrefab] = {
    GameCharacter.Miku: (R.Live.ChallengeLive.CharaMiku, R.Live.ChallengeLive.GroupVirtualSinger),
    GameCharacter.Rin: (R.Live.ChallengeLive.CharaRin, R.Live.ChallengeLive.GroupVirtualSinger),
    GameCharacter.Len: (R.Live.ChallengeLive.CharaLen, R.Live.ChallengeLive.GroupVirtualSinger),
    GameCharacter.Luka: (R.Live.ChallengeLive.CharaLuka, R.Live.ChallengeLive.GroupVirtualSinger),
    GameCharacter.Meiko: (R.Live.ChallengeLive.CharaMeiko, R.Live.ChallengeLive.GroupVirtualSinger),
    GameCharacter.Kaito: (R.Live.ChallengeLive.CharaKaito, R.Live.ChallengeLive.GroupVirtualSinger),
    GameCharacter.Ichika: (R.Live.ChallengeLive.CharaIchika, R.Live.ChallengeLive.GroupLeoneed),
    GameCharacter.Saki: (R.Live.ChallengeLive.CharaSaki, R.Live.ChallengeLive.GroupLeoneed),
    GameCharacter.Honami: (R.Live.ChallengeLive.CharaHonami, R.Live.ChallengeLive.GroupLeoneed),
    GameCharacter.Shiho: (R.Live.ChallengeLive.CharaShiho, R.Live.ChallengeLive.GroupLeoneed),
    GameCharacter.Minori: (R.Live.ChallengeLive.CharaMinori, R.Live.ChallengeLive.GroupMoreMoreJump),
    GameCharacter.Haruka: (R.Live.ChallengeLive.CharaHaruka, R.Live.ChallengeLive.GroupMoreMoreJump),
    GameCharacter.Airi: (R.Live.ChallengeLive.CharaAiri, R.Live.ChallengeLive.GroupMoreMoreJump),
    GameCharacter.Shizuku: (R.Live.ChallengeLive.CharaShizuku, R.Live.ChallengeLive.GroupMoreMoreJump),
    GameCharacter.Kohane: (R.Live.ChallengeLive.CharaKohane, R.Live.ChallengeLive.GroupVividBadSquad),
    GameCharacter.An: (R.Live.ChallengeLive.CharaAn, R.Live.ChallengeLive.GroupVividBadSquad),
    GameCharacter.Akito: (R.Live.ChallengeLive.CharaAkito, R.Live.ChallengeLive.GroupVividBadSquad),
    GameCharacter.Toya: (R.Live.ChallengeLive.CharaToya, R.Live.ChallengeLive.GroupVividBadSquad),
    GameCharacter.Tsukasa: (R.Live.ChallengeLive.CharaTsukasa, R.Live.ChallengeLive.GroupWonderlandsShowtime),
    GameCharacter.Emu: (R.Live.ChallengeLive.CharaEmu, R.Live.ChallengeLive.GroupWonderlandsShowtime),
    GameCharacter.Nene: (R.Live.ChallengeLive.CharaNene, R.Live.ChallengeLive.GroupWonderlandsShowtime),
    GameCharacter.Rui: (R.Live.ChallengeLive.CharaRui, R.Live.ChallengeLive.GroupWonderlandsShowtime),
    GameCharacter.Kanade: (R.Live.ChallengeLive.CharaKanade, R.Live.ChallengeLive.Group25AtNightcord),
    GameCharacter.Mafuyu: (R.Live.ChallengeLive.CharaMafuyu, R.Live.ChallengeLive.Group25AtNightcord),
    GameCharacter.Ena: (R.Live.ChallengeLive.CharaEna, R.Live.ChallengeLive.Group25AtNightcord),
    GameCharacter.Mizuki: (R.Live.ChallengeLive.CharaMizuki, R.Live.ChallengeLive.Group25AtNightcord),
}

CHALLENGE_AWARD_PREFABS: dict[ChallengeLiveAward, PrefabClass] = {
    ChallengeLiveAward.Crystal: R.Live.ChallengeLive.Award.Crystal,
    ChallengeLiveAward.MusicCard: R.Live.ChallengeLive.Award.MusicCard,
    ChallengeLiveAward.MiracleGem: R.Live.ChallengeLive.Award.MiracleGem,
    ChallengeLiveAward.MagicCloth: R.Live.ChallengeLive.Award.MagicCloth,
    ChallengeLiveAward.Coin: R.Live.ChallengeLive.Award.Coin,
    ChallengeLiveAward.IntermediatePracticeScore: R.Live.ChallengeLive.Award.IntermediatePracticeScore,
}

def _skip():
    if server() == 'jp':
        device.click(1, 1)
    elif server() == 'tw' or server() == 'cn' or server() == 'en':
        # TW/CN/EN need side taps; top-left taps do not reliably advance these screens.
        device.click(6, 346)
    else:
        raise NotImplementedError(f'Unsupported server: {server()}')


def select_song(song_name: str):
    kbd = keyboard()
    for _ in Loop():
        if kbd.can_input():
            sleep(0.5)
            break
        elif R.Live.SongSelect.IconSearch.try_click():
            sleep(0.5)
        elif R.Live.SongSelect.ButtonClearSearch.try_click():
            sleep(0.5)
    with kbd:
        kbd.send(song_name)
        sleep(0.2)
        kbd.enter()
    sleep(0.5)

def _configure_ap_multiplier(ap_multiplier: int | Literal['maximum']) -> None:
    rep = task_reporter()
    logger.info(f'Setting AP multiplier to {ap_multiplier}.')
    rep.message(MessageRef('literal', {'zh_CN': '设置 AP 倍率', 'en_US': 'Setting AP multiplier'}))
    # 打开 AP 倍率设置
    for _ in Loop():
        if R.Live.ApMultiplierDialog.TextTip.find():
            logger.debug('AP multiplier dialog opened.')
            sleep(1)
            break
        elif R.Live.ButtonApMultiplierSettings.try_click():
            logger.debug('Clicked AP multiplier settings button.')
    def _read_current_multiplier() -> int:
        current_multiplier = ocr.ocr(R.Live.ApMultiplierDialog.BoxApNumber).squash().numbers()
        if not current_multiplier:
            raise RuntimeError('Failed to read current AP multiplier.')
        return int(current_multiplier[0])

    def _set_maximum() -> None:
        for i in range(12):
            plus_btn = R.Live.ApMultiplierDialog.ButtonPlus.q(enabled=True).find()
            if plus_btn is None:
                logger.info('Maximum AP multiplier reached.')
                return
            plus_btn.click()
            logger.debug(f'Clicked AP multiplier plus button while finding maximum. ({i + 1}/12)')
            sleep(0.3)
            device.screenshot()
        raise RuntimeError('Failed to find maximum AP multiplier after 12 attempts.')

    # 执行
    if ap_multiplier == 'maximum':
        _set_maximum()
    else:
        retry_count = 0

        def _set(ap_multiplier: int) -> bool:
            # 设置 AP 倍率
            current_multiplier = _read_current_multiplier()
            logger.debug(f'Current AP multiplier: {current_multiplier}, target: {ap_multiplier}')
            # 计算点击方向与次数
            if current_multiplier < ap_multiplier:
                button = R.Live.ApMultiplierDialog.ButtonPlus
                button_name = 'plus'
                times = ap_multiplier - current_multiplier
            elif current_multiplier > ap_multiplier:
                button = R.Live.ApMultiplierDialog.ButtonMinus
                button_name = 'minus'
                times = current_multiplier - ap_multiplier
            else:
                logger.debug('Current AP multiplier already at target.')
                return True
            # 执行
            for i in range(times):
                button.click()
                logger.debug(f'Clicked AP multiplier {button_name} button. ({i + 1}/{times})')
                sleep(0.3)
            return False

        while True:
            device.screenshot()
            try:
                if _set(ap_multiplier):
                    break
            except Exception:
                logger.exception('Error setting AP multiplier')
            sleep(0.5)
            retry_count += 1
            if retry_count >= 5:
                raise RuntimeError('Failed to set AP multiplier after 5 attempts.')
    # 然后关闭弹窗
    R.Live.ApMultiplierDialog.ButtonConfirm.wait().click()
    sleep(0.5)


def _configure_auto_live(live_mode: LiveMode) -> bool:
    rep = task_reporter()
    check = AnyOf[
        R.Live.SwitchAutoLiveOff,
        R.Live.SwitchAutoLiveOn
    ].wait()

    def _turn_off_auto():
        if check.prefab == R.Live.SwitchAutoLiveOn:
            check.click()
            logger.debug('Clicked auto live switch to turn off.')
            sleep(0.3)

    # 设置自动演出设置
    # 消耗全部 AP
    if live_mode == 'all':
        chose = False
        # 要先关掉自动，然后再走打开的逻辑
        _turn_off_auto()
        for _ in Loop(interval=0.6):
            if R.Live.SwitchAutoLiveOn.find():
                logger.debug('Auto live switch checked on.')
                break
            elif R.Live.TextAtLeastOneAp.find():
                logger.info('No AP left to enable auto live. Exiting.')
                rep.message(MessageRef('literal', {'zh_CN': 'AP 不足，正在退出', 'en_US': 'Not enough AP, exiting'}))
                return False
            elif R.Live.ButtonAutoLiveSettings.try_click():
                logger.debug('Clicked auto live settings button.')
            elif not chose and R.Live.TextAutoLiveUntilInsufficient.find():
                device.click()
                logger.debug('Chose auto live until insufficient AP.')
                sleep(0.3)
                chose = True
            elif R.Live.ButtonDecideAutoLive.try_click():
                logger.debug('Clicked decide auto live button.')
                sleep(0.3)
        return True
    # 进行一次 AUTO
    elif live_mode == 'once':
        for _ in Loop(interval=0.6):
            if R.Live.SwitchAutoLiveOn.find():
                logger.debug('Auto live switch checked on.')
                break
            elif R.Live.TextAtLeastOneAp.find():
                logger.info('No AP left to enable auto live. Exiting.')
                return False
            elif R.Live.SwitchAutoLiveOff.try_click():
                logger.debug('Clicked auto live switch.')
                sleep(0.3)
        return True
    # 脚本自动演出
    elif live_mode == 'script':
        # 先关掉游戏 AUTO
        _turn_off_auto()
    return True


def _configure_unit() -> None:
    rep = task_reporter()
    logger.info('Auto setting unit.')
    rep.message(MessageRef('literal', {'zh_CN': '自动编队中', 'en_US': 'Auto team setup'}))
    # 首先打开自动编队
    for _ in Loop():
        if R.Live.AutoSetDialog.TextUnitRecommend.find():
            logger.debug('Auto set unit dialog opened.')
            sleep(0.3)
            break
        elif R.Live.ButtonSetRecommendUnit.try_click():
            logger.debug('Clicked auto set unit button.')
    # 然后编队
    rec_type_btn = R.Live.AutoSetDialog.TextRecommend.try_wait(timeout=1)
    if rec_type_btn:
        logger.debug('Setting unit with recommend type.')
        rec_type_btn.click()
        sleep(0.3)
    else:
        logger.debug('Recommend type button not found. Not during a event.')
    logger.debug('Clicking イベントメンバー button.')
    for _ in Loop():
        btn = (
            R.Live.AutoSetDialog.TextEventMember.find() or
            R.Live.AutoSetDialog.TextUnitRecommend.find()
        )
        if btn:
            btn.click()
            break
    sleep(0.3)
    logger.debug('Clicked あすすめ button.')
    R.Live.AutoSetDialog.ButtonConfirm.wait().click()
    sleep(0.3)
    logger.debug('Closed auto set unit dialog.')


def _run_live(live_mode: LiveMode, debug_enabled: bool, latency_compensation_ms: int = 0) -> None:
    # 开始演出
    logger.debug('Clicking start live button.')
    R.Live.ButtonStartLive.wait().click()
    if live_mode == 'script':
        analyzer = RhythmGameAnalyzer(
            device,
            R.Live.TextLife.template.pixels,
            debug=debug_enabled,
            stop_check=R.Live.TextScoreRank.exists,
            latency_compensation_ms=latency_compensation_ms,
        )
        analyzer.run()
    else:
        sleep(74.8 + 5)  # 孑然妒火（最短曲） + 5s 缓冲


def _wait_live_end(live_mode: LiveMode) -> None:
    rep = task_reporter()
    is_mutiple_auto = (live_mode == 'all' or isinstance(live_mode, int))
    for _ in Loop():
        # 结束条件
        if is_mutiple_auto:
            # 指定演出次数或直到 AP 不足
            # 结束条件是「已完成指定次数的演出」提示
            if R.Live.TextAutoLiveCompleted.exists():
                _skip()
                rep.message(MessageRef('literal', {'zh_CN': 'AP 不足，正在退出', 'en_US': 'Not enough AP, exiting'}))
                logger.info('Auto lives all completed.')
                sleep(0.3)
                break
        else:
            # 单次演出
            # 结束条件是「SCORERANK」提示
            if R.Live.TextScoreRank.exists():
                logger.debug('Waiting for SCORERANK')
                sleep(1) # 等待 SCORERANK 动画完成
                device.click_center()
                break


def _settle_to_home() -> bool:
    if at_home():
        return True
    if (server() == 'tw' or server() == 'en') and R.Live.ButtonLiveCompletedOk.try_click():
        logger.debug('Clicked live completed ok button.')
    _skip()
    sleep(0.6)
    return False


def _settle_to_select() -> bool:
    # 返回选歌界面要点“返回歌曲选择”按钮
    if R.Live.ButtonLiveCompletedNext.try_click():
        logger.debug('Clicked live completed ok button.')
    elif R.Live.ButtonGoSongSelect.try_click():
        logger.debug('Clicked select song button.')
    elif at_song_select():
        logger.debug('Now at song select.')
        return True
    # 处理歌曲 RANK 奖励
    elif R.Live.TextScoreRankReward.exists():
        if R.Live.ButtonCloseScoreRankReward.try_click():
            logger.debug('Clicked claim score rank reward button.')
    # 处理 RANK UP 升级
    elif R.Live.TextLevelUpBouns.exists():
        _skip()
        logger.debug('Skip RANK UP bonus screen finished.')
    # RANK UP 升级后的奖励获得提示
    elif R.Cm.TextAwardClaimed.exists():
        _skip()
        logger.debug('Skip RANK UP bonus reward claimed screen finished.')
    else:
        logger.debug('Waiting for reward screen finished.')
    return False


def _finish_live(
    return_to: Literal['home'] | Literal['select'] | None,
    finish_pre_check: Callable[[], tuple[bool, bool]] | None,
) -> bool:
    rep = task_reporter()
    if return_to is None:
        return True
    # 返回
    rep.message(MessageRef('literal', {'zh_CN': '结算中', 'en_US': 'Settling results'}))
    for _ in Loop(interval=0.5):
        if finish_pre_check:
            should_skip, should_break = finish_pre_check()
            if should_break:
                break
            if should_skip:
                continue
        # 返回主页只要一直点就可以了
        if return_to == 'home':
            if _settle_to_home():
                break
        elif return_to == 'select':
            if _settle_to_select():
                break
    return True


def _enter_song_select() -> None:
    reporter = task_reporter()
    reporter.message(MessageRef('literal', {'zh_CN': '进入单人演出', 'en_US': 'Entering solo live'}))
    # 进入单人演出
    for _ in Loop(interval=0.6):
        if R.Hud.ButtonLive.q(threshold=0.55).find():
            device.click()
            logger.debug('Clicked home LIVE button.')
            sleep(1)
        elif R.Live.ButtonSoloLive.try_click():
            logger.debug('Clicked SoloLive button.')
        elif at_song_select():
            logger.debug('Now at song select.')
            break
        else:
            _skip()


def _prepare_solo_live(song_select_mode: SongChoiceMode | Literal['list_next'], song_name: str | None) -> None:
    _enter_song_select()
    if song_select_mode == 'specified':
        if not song_name:
            raise ValueError('song_name is required when song_select_mode is specified.')
        select_song(song_name)
    elif song_select_mode == 'random':
        # 点一下随机按钮
        R.Live.SongSelect.ButtonRandom.wait().click()
        sleep(1)
        # 然后等歌曲稳定
        R.Live.SongSelect.TextVo.wait()
    elif song_select_mode == 'list_next':
        next_song()
    enter_unit_select()


def _start_single_live_run(
    live_mode: LiveMode,
    auto_set_unit: bool,
    ap_multiplier: ApMultiplier,
    song_select_mode: SongChoiceMode,
    song_name: str | None,
    debug_enabled: bool = False,
    latency_compensation_ms: int = 0,
) -> bool:
    _prepare_solo_live(song_select_mode, song_name)
    return start_auto_live(
        live_mode,
        return_to='home',
        debug_enabled=debug_enabled,
        auto_set_unit=auto_set_unit,
        ap_multiplier=ap_multiplier,
        latency_compensation_ms=latency_compensation_ms,
    )

@action('演出', screenshot_mode='manual')
def start_auto_live(
    live_mode: LiveMode = 'all',
    *,
    return_to: Literal['home'] | Literal['select'] | None = 'home',
    finish_pre_check: Callable[[], tuple[bool, bool]] | None = None,
    debug_enabled: bool = False,
    auto_set_unit: bool = False,
    ap_multiplier: ApMultiplier = None,
    latency_compensation_ms: int = 0,
) -> bool:
    """
    前置：位于编队界面\n
    结束：首页、选歌界面或 LIVE CLEAR 画面

    :param live_mode: 自动演出设置。\n
        * `"all"`: 自动演出直到 AP 不足
        * 任意整数: 自动演出指定次数
        * `"once"`: 自动演出一次
        * `"script"`: 脚本自动演出一次
        * `None`: 不自动演出
    :param return_to: 返回位置。\n
        * `"home"`: 返回首页
        * `"select"`: 返回选歌界面（已弃用，仅保留兼容）
        * `None`: 不返回，直接在 LIVE CLEAR 或「已完成指定次数的演出」画面结束
    :param finish_pre_check:
        结束演出时的额外处理，在检查循环的开始处调用。返回 `(should_skip, should_break)`。
        * `should_skip`: 如果 True，则跳过当前循环。
        * `should_break`: 如果 True，则结束循环。
        如果 `should_skip` 为 True，则 `should_break` 会被忽略。
    :param debug_enabled: 是否启用调试模式，启用后会在自动演出时显示更多日志，并在脚本自动演出时显示节奏游戏分析器的调试信息。
    :param auto_set_unit: 是否在演出前自动编队
    :param ap_multiplier: AP 倍率，范围 [0, 10]；若为 "maximum"，表示设置为当前可用最大值；若为 None，表示保持现状。
    :param latency_compensation_ms: 延迟补偿（毫秒），仅脚本自动演出生效。按 OpenSekai 公式换算为像素后提前按下。
    :raises NotImplementedError: 如果未实现的功能被调用。
    :raises ValueError: 延迟补偿为负数或超过 2000ms 时。
    :return: 若为 False，表示因为 AP 不足没有进行演出。
    """
    if live_mode is None or isinstance(live_mode, int):
        raise NotImplementedError('Not implemented yet.')
    if not (0 <= latency_compensation_ms <= 2000):
        raise ValueError(f'latency_compensation_ms must be between 0 and 2000, got {latency_compensation_ms}.')
    rep = task_reporter()
    rep.message(MessageRef('literal', {'zh_CN': '准备开始演出', 'en_US': 'Preparing live'}))
    if return_to == 'select':
        logger.warning(
            "return_to='select' is deprecated; prefer return_to='home' and re-enter song select manually."
        )
    # 等待编队界面
    AnyOf[
        R.Live.SwitchAutoLiveOff,
        R.Live.SwitchAutoLiveOn
    ].wait()
    # 设置 AP 倍率
    if ap_multiplier is not None:
        _configure_ap_multiplier(ap_multiplier)
    # 配置 AUTO 设置
    if not _configure_auto_live(live_mode):
        return False
    # 自动编队
    if auto_set_unit:
        _configure_unit()
    logger.info('Auto live setting finished.')
    # 演出
    rep.message(MessageRef('literal', {'zh_CN': '演出中', 'en_US': 'Live in progress'}))
    _run_live(live_mode, debug_enabled, latency_compensation_ms)
    _wait_live_end(live_mode)
    return _finish_live(return_to, finish_pre_check)

@action('选歌', screenshot_mode='manual')
def enter_unit_select():
    """
    前置：位于选歌界面\n
    结束：位于编队界面
    """
    for _ in Loop(interval=0.6):
        if btn_start := at_song_select():
            device.click(btn_start)
            logger.debug('Clicked start live button.')
            break
    logger.info('Song select finished.')

@action('单人演出', screenshot_mode='manual')
def solo_live(plan: OncePlan | SingleLoopPlan | ListLoopPlan):
    """
    :param plan: 单人演出执行计划。
    """
    if isinstance(plan, (SingleLoopPlan, ListLoopPlan)) and plan.loop_count is not None and plan.loop_count <= 0:
        raise ValueError('loop_count must be positive.')
    if plan.ap_multiplier is not None and plan.ap_multiplier != 'maximum' and not (0 <= plan.ap_multiplier <= 10):
        raise ValueError('ap_multiplier must be between 0 and 10, "maximum", or None.')
    if not (0 <= plan.latency_compensation_ms <= 2000):
        raise ValueError(f'latency_compensation_ms must be between 0 and 2000, got {plan.latency_compensation_ms}.')
    if isinstance(plan, (OncePlan, SingleLoopPlan)) and plan.song_select_mode == 'specified' and not plan.song_name:
        raise ValueError('song_name is required when song_select_mode is specified.')
    reporter = task_reporter()
    auto_set_unit = plan.auto_set_unit
    count = 0
    if isinstance(plan, OncePlan):
        _prepare_solo_live(plan.song_select_mode, plan.song_name)
        start_auto_live('once', return_to='home', auto_set_unit=auto_set_unit, ap_multiplier=plan.ap_multiplier, latency_compensation_ms=plan.latency_compensation_ms)
        return
    if isinstance(plan, SingleLoopPlan):
        # 单曲循环
        max_count = plan.loop_count or float('inf')
        # 游戏内 AUTO
        if plan.play_mode == 'game_auto':
            reporter.message(MessageRef('literal', {'zh_CN': '开始单曲循环（游戏自动）', 'en_US': 'Starting single-song loop (game auto)'}))
            _prepare_solo_live(plan.song_select_mode, plan.song_name)
            start_auto_live('all', return_to='home', auto_set_unit=auto_set_unit, ap_multiplier=plan.ap_multiplier, latency_compensation_ms=plan.latency_compensation_ms)
            reporter.message(MessageRef('literal', {'zh_CN': '单曲循环完成，返回首页', 'en_US': 'Single-song loop complete, returning home'}))
        # 脚本自动
        else:
            total = (int(max_count) if max_count != float('inf') else None)
            reporter.message(MessageRef('literal', {'zh_CN': '开始单曲循环（脚本自动）', 'en_US': 'Starting single-song loop (script auto)'}))
            with reporter.phase(MessageRef('progress.phase.single_loop'), total=total) as phase:
                first_run = True
                while True:
                    if not _start_single_live_run(
                        'script',
                        auto_set_unit=auto_set_unit,
                        ap_multiplier=plan.ap_multiplier if first_run else None,
                        song_select_mode=plan.song_select_mode,
                        song_name=plan.song_name,
                        debug_enabled=plan.debug_enabled,
                        latency_compensation_ms=plan.latency_compensation_ms,
                    ):
                        break
                    first_run = False
                    count += 1
                    phase.step(f'已完成 {count} 次单曲循环')
                    if count >= max_count:
                        logger.info(f'Completed {count} loops.')
                        break
            reporter.message(MessageRef('literal', {'zh_CN': '单曲循环完成，返回首页', 'en_US': 'Single-song loop complete, returning home'}))
        return
    if isinstance(plan, ListLoopPlan):
        # 列表循环
        max_count = plan.loop_count or float('inf')
        total = (int(max_count) if max_count != float('inf') else None)
        reporter.message(MessageRef('literal', {'zh_CN': '开始列表循环', 'en_US': 'Starting list loop'}))
        with reporter.phase(MessageRef('progress.phase.list_loop'), total=total) as phase:
            first_run = True
            for _ in Loop():
                _prepare_solo_live(plan.loop_song_mode, None)
                if not start_auto_live(
                    'once' if plan.play_mode == 'game_auto' else 'script',
                    return_to='home',
                    debug_enabled=plan.debug_enabled,
                    auto_set_unit=auto_set_unit,
                    ap_multiplier=plan.ap_multiplier if first_run else None,
                    latency_compensation_ms=plan.latency_compensation_ms,
                ):
                    logger.info('No AP left for list loop. Stopping.')
                    go_home()
                    break
                first_run = False
                count += 1
                logger.info(f'Song looped. {count}/{max_count}')
                phase.step(f'已完成 {count} 次列表循环')
                if count >= max_count:
                    break
        reporter.message(MessageRef('literal', {'zh_CN': '列表循环完成', 'en_US': 'List loop complete'}))
        return
    assert_never(plan)

@action('挑战演出', screenshot_mode='manual')
def challenge_live(
    character: GameCharacter
):
    rep = task_reporter()
    rep.message(MessageRef('literal', {'zh_CN': '进入挑战演出', 'en_US': 'Entering challenge live'}))
    # 进入挑战演出
    for _ in Loop(interval=0.6):
        if R.Hud.ButtonLive.q(threshold=0.55).try_click():
            logger.debug('Clicked home LIVE button.')
            sleep(1)
        elif btn := R.Live.ButtonChallengeLive.find():
            if not color.find('#ff5589', rect=R.Live.BoxChallengeLiveRedDot, threshold=0.6):
                logger.info("Today's challenge live already cleared.")
                return
            device.click(btn)
            logger.debug('Clicked ChallengeLive button.')
        elif R.Live.ChallengeLive.TextSelectCharacter.find():
            logger.debug('Now at character select.')
            break
        elif R.Live.ChallengeLive.GroupVirtualSinger.try_click():
            # 为了防止误触某个角色，导致次数不够提示弹出来，挡住 TextSelectCharacter
            # 文本，结果一直卡在 TextSelectCharacter 识别上。
            # 加上这个点击用于取消次数不足提示。
            logger.debug('Clicked group virtual singer.')
            sleep(1)

    # 选择角色
    rep.message(MessageRef('literal', {'zh_CN': f'选择角色：{character.value}', 'en_US': f'Selecting character: {character.value}'}))
    logger.info(f'Selecting character: {character.value}')
    char, group = CHARACTER_PREFABS[character]
    for _ in Loop(interval=0.6):
        if char.try_click():
            logger.debug('Clicked character.')
        elif group and group.try_click():
            logger.debug('Clicked group for character.')
        elif at_song_select():
            logger.debug('Now at song select.')
            break
    enter_unit_select()
    # 处理奖励
    def claim_reward():
        # 选择奖励
        if R.Live.ChallengeLive.TextWeeklyAward.find():
            if CHALLENGE_AWARD_PREFABS[conf().tasks.challenge_live.award].try_click():
                logger.debug('Clicked award.')
                sleep(0.3)
                return True, False
        # 确认领取提示
        elif R.Live.ChallengeLive.TextAwardClaimConfirm.find():
            if R.Live.ChallengeLive.ButtonConfirm.try_click():
                logger.debug('Clicked confirm award claim.')
                sleep(0.3)
                return True, False
        return False, False
    rep.message(MessageRef('literal', {'zh_CN': '开始挑战演出', 'en_US': 'Starting challenge live'}))
    start_auto_live('once', finish_pre_check=claim_reward, auto_set_unit=False, ap_multiplier=None)
    rep.message(MessageRef('literal', {'zh_CN': '挑战演出完成，返回首页', 'en_US': 'Challenge live complete, returning home'}))
    go_home()


class AutoLivePayloadError(ValueError):
    """auto_live payload 解析错误，携带 i18n 翻译键与参数。

    错误身份用 ``key`` + ``params`` 承载，显示层（Qt 控制器）据此按界面语言
    渲染；``str(exc)`` 渲染 zh_CN 默认文本，供 CLI 等无 i18n 上下文的调用方
    直接输出，保证任务层不感知界面语言。

    :param key: iaa.i18n 翻译键，如 ``auto_live.error.count_positive``。
    :param params: 翻译模板的格式化参数，如 ``mode='xxx'``。
    """

    def __init__(self, key: str, /, **params: object) -> None:
        text = RESOLVER.resolve(key, language='zh_CN')
        super().__init__(text.format(**params) if params else text)
        self.key = key
        self.params = params


def normalize_song_name_input(value: str) -> str | None:
    """归一化 payload 中的歌曲名称输入。

    :param value: 原始输入，可能为空串、旧版「保持不变」值或哨兵 ``SONG_KEEP_UNCHANGED``。
    :return: 有效歌曲名称；空输入、「保持不变」或哨兵时返回 None。
    """
    normalized = (value or '').strip()
    if not normalized or normalized in LEGACY_SONG_KEEP:
        return None
    return normalized


def _normalize_ap_multiplier_raw(raw: object) -> ApMultiplier:
    """归一化 payload 中的 AP 倍率原始值。

    兼容 None/空串、旧版中文「保持现状」与哨兵 ``AP_KEEP_UNCHANGED``（返回 None）、
    ``'maximum'`` 以及 0-10 的整数（或整数字符串）。

    :raises AutoLivePayloadError: 数值非法或超出 0-10 范围时。
    """
    if raw in (None, '', *LEGACY_AP_KEEP):
        return None
    if raw == 'maximum':
        return 'maximum'
    try:
        ap_multiplier = int(raw)
    except ValueError as exc:
        raise AutoLivePayloadError('auto_live.error.ap_multiplier') from exc
    if not (0 <= ap_multiplier <= 10):
        raise AutoLivePayloadError('auto_live.error.ap_multiplier')
    return ap_multiplier


def auto_live_payload_to_plan(payload: dict[str, Any]) -> SingleLoopPlan | ListLoopPlan:
    """把 GUI 导出/CLI 传入的 auto_live payload 解析为演出计划。

    这是 payload 解析的唯一权威实现（Qt models 侧复用，勿另建副本）。

    :param payload: 原始 payload，含 countMode/loopMode/playMode/apMultiplier/songName 等键。
    :return: 解析出的 :class:`SingleLoopPlan` 或 :class:`ListLoopPlan`。
    :raises AutoLivePayloadError: 指定次数非正整数、次数模式/AP 倍率/循环模式非法时。
    """
    count_mode = str(payload.get('countMode') or 'specify')
    loop_mode = str(payload.get('loopMode') or 'list')
    auto_mode = str(payload.get('playMode') or 'game_auto')
    ap_multiplier_raw = payload.get('apMultiplier', AP_KEEP_UNCHANGED)
    debug_enabled = bool(payload.get('debugEnabled'))
    auto_set_unit = bool(payload.get('autoSetUnit'))
    song_name = normalize_song_name_input(str(payload.get('songName') or ''))

    latency_raw = str(payload.get('latencyCompensationMs', '0') or '0').strip()
    if 'latencyCompensationPx' in payload:
        raise ValueError('latencyCompensationPx 已废弃，请改填毫秒（latencyCompensationMs）。')
    if not latency_raw.isdigit() or not (0 <= int(latency_raw) <= 2000):
        raise ValueError('延迟补偿必须为 0 到 2000 之间的整数（毫秒）。')
    latency_compensation_ms = int(latency_raw)

    count: int | None = None
    if count_mode == 'specify':
        raw_count = str(payload.get('count') or '').strip()
        if not raw_count.isdigit() or int(raw_count) <= 0:
            raise AutoLivePayloadError('auto_live.error.count_positive')
        count = int(raw_count)
    elif count_mode != 'all':
        raise AutoLivePayloadError('auto_live.error.unknown_count_mode', mode=count_mode)

    ap_multiplier = _normalize_ap_multiplier_raw(ap_multiplier_raw)

    if loop_mode == 'single':
        return SingleLoopPlan(
            loop_count=count,
            song_select_mode='specified' if song_name else 'current',
            song_name=song_name,
            play_mode='script_auto' if auto_mode == 'script_auto' else 'game_auto',
            debug_enabled=debug_enabled,
            ap_multiplier=ap_multiplier,
            auto_set_unit=auto_set_unit,
            latency_compensation_ms=latency_compensation_ms,
        )
    if loop_mode in ('list', 'random'):
        return ListLoopPlan(
            loop_count=count,
            loop_song_mode='random' if loop_mode == 'random' else 'list_next',
            play_mode='script_auto' if auto_mode == 'script_auto' else 'game_auto',
            debug_enabled=debug_enabled,
            ap_multiplier=ap_multiplier,
            auto_set_unit=auto_set_unit,
            latency_compensation_ms=latency_compensation_ms,
        )
    raise AutoLivePayloadError('auto_live.error.unknown_loop_mode', mode=loop_mode)

