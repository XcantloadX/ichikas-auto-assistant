# ruff: noqa: E701
from typing import Annotated, Literal
from pydantic import BaseModel, Field
from iaa.definitions.enums import (
    LinkAccountOptions,
    GameCharacter,
    ChallengeLiveAward,
    ShopItem,
)
from iaa.definitions.consts import ServerName


# ── 设备生命周期 ──────────────────────────────────────────────────────────────

class MuMuDevice(BaseModel):
    type: Literal['mumu_v5', 'mumu']
    instance_id: str | None = None
    check_and_start: bool = False

class CustomDevice(BaseModel):
    type: Literal['custom']
    check_and_start: bool = False
    start_command: str = ''
    wait_start_command: bool = False
    stop_command: str = ''
    running_command: str = ''

class NoDevice(BaseModel):
    type: Literal['none']

class PlayCoverDevice(BaseModel):
    type: Literal['playcover']
    check_and_start: bool = False

class AvdDevice(BaseModel):
    type: Literal['avd']
    avd_name: str | None = None     # None 表示取第一个可用 AVD
    sdk_path: str | None = None     # Android SDK 根目录；None 则自动查找
    extra_args: str = ''            # 追加到 emulator 命令行的额外参数（空格分隔）
    check_and_start: bool = False

DeviceLifecycle = Annotated[
    MuMuDevice | CustomDevice | NoDevice | PlayCoverDevice | AvdDevice,
    Field(discriminator='type')
]


# ── ADB 连接 ──────────────────────────────────────────────────────────────────

class AutoConnection(BaseModel):
    """MuMu 专用，连接信息由程序从 MuMu SDK 自动获取。"""
    type: Literal['auto']

class UsbConnection(BaseModel):
    type: Literal['usb']
    device_serial: str = ''        # 留空自动选第一个 USB 设备

class TcpConnection(BaseModel):
    type: Literal['tcp']
    ip: str = '127.0.0.1'
    port: int | None = None
    run_adb_connect: bool = True
    device_serial: str = ''        # 留空则默认 ip:port

DeviceConnection = Annotated[
    AutoConnection | UsbConnection | TcpConnection,
    Field(discriminator='type')
]


# ── 设备总配置 ────────────────────────────────────────────────────────────────

class DeviceConfig(BaseModel):
    lifecycle: DeviceLifecycle = Field(default_factory=lambda: MuMuDevice(type='mumu_v5'))
    connection: DeviceConnection = Field(default_factory=lambda: AutoConnection(type='auto'))
    control_impl: Literal['auto', 'nemu_ipc', 'scrcpy', 'qemu_grpc', 'playcover'] = 'auto'
    """控制方式。

    * `"auto"`：自动。由 MaaFramework 的 ADB 后端按设备能力自动挑选截图/输入方式。
    * `"nemu_ipc"`：MuMu 专用，Maa ADB 的 EmulatorExtras（`external_renderer_ipc`）。
    * `"scrcpy"`：Scrcpy 控制方式（可启用虚拟屏）。
    * `"qemu_grpc"`：AVD 专用，直接读取模拟器帧缓冲。
    * `"playcover"`：PlayCover（macOS）专用，由 lifecycle 固定，不走 ADB。
    """
    scrcpy_virtual_display: bool = False
    """启用后由随包的外部 ``scrcpy.exe`` 创建虚拟屏，应用只附加到该屏（仅 Windows）。"""
    check_game_installed: bool = True
    """启动前校验 ``game.server`` 对应的游戏包是否已安装；使用非官方渠道包时可设为 ``False`` 跳过。"""
    stop_on_finish: bool = False
    target_screenshot_interval: float | None = None
    """最小截图间隔，单位为秒。为 None 时不限制截图速度。"""


# ── 游戏配置（仅游戏层面） ────────────────────────────────────────────────────

class GameConfig(BaseModel):
    server: ServerName = 'jp'
    link_account: LinkAccountOptions = 'no'
    """
    是否引继账号。

    * `"no"`： 不引继账号
    * `"google"`： 引继 Google 账号
    * `"google_play"`： 引继 Google Play 账号
    """


class LiveConfig(BaseModel):
    enabled: bool = False
    mode: Literal['auto'] = 'auto'
    song_name: str | None = None
    count_mode: Literal['once', 'all', 'specify'] = 'all'
    """
    演出次数模式。

    * `"once"`： 一次。
    * `"all"`： 直到 AP 不足。
    * `"specify"`： 指定次数。
    """
    count: int | None = None
    """
    指定次数。
    """
    auto_set_unit: bool = False
    """演出前是否自动编队"""
    ap_multiplier: int | Literal['maximum'] | None = 'maximum'
    """AP 倍率。'maximum' 表示当前可用最大值，None 表示保持现状。"""
    append_fc: bool = False
    """是否在常规演出后追加一次 Full Combo 演出。"""
    prepend_random: bool = False
    """是否在常规演出前追加一首随机歌曲。"""


class ChallengeLiveConfig(BaseModel):
    enabled: bool = True
    characters: list[GameCharacter] = [GameCharacter.Ichika]
    award: ChallengeLiveAward = ChallengeLiveAward.Crystal


class CmConfig(BaseModel):
    enabled: bool = True
    watch_ad_wait_sec: int = 70



class EventStoreConfig(BaseModel):
    enabled: bool = False
    purchase_items: list[ShopItem] = [
        ShopItem.ITEM_CRYSTAL,
        ShopItem.ITEM_3STAR_MEMBER,
    ]


class StartGameConfig(BaseModel):
    enabled: bool = True


class ActivityStoryConfig(BaseModel):
    enabled: bool = False


class GiftConfig(BaseModel):
    enabled: bool = True


class AreaConvosConfig(BaseModel):
    enabled: bool = False


class MissionRewardsConfig(BaseModel):
    enabled: bool = True


class TasksConfig(BaseModel):
    """所有常规任务的配置，task_id 与字段名一一对应。"""
    start_game: StartGameConfig = StartGameConfig()
    solo_live: LiveConfig = LiveConfig()
    challenge_live: ChallengeLiveConfig = ChallengeLiveConfig()
    activity_story: ActivityStoryConfig = ActivityStoryConfig()
    cm: CmConfig = CmConfig()
    gift: GiftConfig = GiftConfig()
    area_convos: AreaConvosConfig = AreaConvosConfig()
    event_shop: EventStoreConfig = EventStoreConfig()
    mission_rewards: MissionRewardsConfig = MissionRewardsConfig()

    def is_enabled(self, task_id: str) -> bool:
        task_conf = getattr(self, task_id, None)
        if task_conf is None or not hasattr(task_conf, 'enabled'):
            raise ValueError(f"Unknown or non-toggleable task: {task_id!r}")
        return bool(task_conf.enabled)


class DeveloperConfig(BaseModel):
    dump_sekai_home_enabled: bool = False
    sekai_dump_post_process: bool = False
    screen_recording_enabled: bool = False


class SchedulerConfig(BaseModel):
    continue_on_error: bool = False
