from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, cast

from kotonebot.client.host.protocol import Instance
from kotonebot.client.playcover import PlaycoverApp
from kotonebot.errors import UserFriendlyError

from iaa.application.service.avd import AvdInstance
from iaa.application.service.custom_emulator import CustomEmulatorInstance
from iaa.application.service.external_scrcpy import ExternalScrcpyManager
from iaa.config.schemas import (
    AvdDevice,
    CustomDevice,
    DeviceConfig,
    MuMuDevice,
    NoDevice,
    PlayCoverDevice,
    TcpConnection,
    UsbConnection,
)
from iaa.definitions.consts import package_by_server
from iaa.utils import asset_path

_SCRCPY_BUNDLED_VERSION = '3.3.1'

if TYPE_CHECKING:
    from kotonebot.client.device import Device
    from kotonebot.client.host import AdbHostConfig
    from kotonebot.client.host.protocol import HostProtocol, MaaAdbHostConfig
    from kotonebot.client.implements.scrcpy import ScrcpyConfig

ResolvedHostTarget = Instance[Any] | PlaycoverApp

logger = logging.getLogger(__name__)


def mumu_maa_adb_config() -> 'MaaAdbHostConfig':
    """构造 MuMu 专用 Maa ADB 主机配置。

    截图与输入都只启用 Maa 的 ``EmulatorExtras`` 实现，即 MuMu 自己的
    ``external_renderer_ipc``（``nemu_ipc`` 控制方式的替代实现，改由
    MaaFramework 调度）。不混入 ADB 截图/注入，避免两套通道画面不同步。

    :return: 供 ``create_device('maa_adb', ...)`` 使用的主机配置。
    """
    from kotonebot.client.host.protocol import MaaAdbHostConfig
    from kotonebot.client.implements import (
        MaaAdbInputMethodEnum,
        MaaAdbScreencapMethodEnum,
    )

    return MaaAdbHostConfig(
        screencap_methods=MaaAdbScreencapMethodEnum.EmulatorExtras,
        input_methods=MaaAdbInputMethodEnum.EmulatorExtras,
    )


@dataclass
class ResolvedHost:
    """lifecycle 解析结果。只含 host/instance，不含 device driver。

    把 scheduler 原本散落在 _maybe_start / _stop_lifecycle 里的"是否由我启动"
    状态显式化，交还调用方决定何时 stop。
    """

    host: ResolvedHostTarget
    """已解析的可运行 host / instance 对象（非 HostProtocol 类本身）。"""

    started_by_us: bool
    """本次是否由 factory 启动 host。"""

    stop_callback: Callable[[], None] | None
    """``started_by_us`` 为真时的 ``host.stop`` 回调，否则为 ``None``。"""

    impl: str
    """透传 / 短路标记（如 ``'playcover'``），供 :meth:`DeviceFactory.create_device` 分发。"""


class DeviceFactory:
    """所有设备创建的单一入口。

    两条轴：
      resolve_host()  —— 轴 1：lifecycle 解析（MuMu / Custom / NoDevice / Avd / PlayCover）
      create_device() —— 轴 2：impl 选择（auto / nemu_ipc / scrcpy / qemu_grpc / playcover）
    """

    def __init__(
        self,
        config_service,
        external_scrcpy: ExternalScrcpyManager | None = None,
    ) -> None:
        """创建设备工厂。

        :param config_service: 配置服务，需提供 ``conf`` 属性以读取当前设备与游戏配置。
        :param external_scrcpy: 外部 scrcpy 进程管理器；默认按 config 自建一个 per-tab 实例。
        """
        self._config = config_service
        self._external_scrcpy = external_scrcpy or ExternalScrcpyManager(config_service)

    def resolve_host(
        self,
        device_conf: DeviceConfig,
        *,
        impl_hint: str,
    ) -> ResolvedHost:
        """按 lifecycle 类型解析出可运行的 host/instance。

        纯 lifecycle 轴，不做 impl 分发（AVD + qemu_grpc 的启动前准备为例外）。

        :param device_conf: 设备配置。
        :param impl_hint: 控制实现提示，用于校验 lifecycle 兼容性，以及 AVD qemu_grpc 启动参数门控。
        :return: 解析结果，含 host 与可选的 ``stop_callback``。
        :raises UserFriendlyError: 设备未运行、类型不兼容或配置无效时。
        :raises ValueError: lifecycle 类型未知或 impl 不支持当前 lifecycle 时。
        :raises RuntimeError: host 查询失败或 MuMu 应用保活冲突时。
        """
        lifecycle = device_conf.lifecycle
        connection = device_conf.connection

        if isinstance(lifecycle, MuMuDevice):
            return self._resolve_mumu(lifecycle, impl_hint=impl_hint)
        if isinstance(lifecycle, CustomDevice):
            return self._resolve_custom(lifecycle, connection, impl_hint=impl_hint)
        if isinstance(lifecycle, NoDevice):
            return self._resolve_no_device(connection, impl_hint=impl_hint)
        if isinstance(lifecycle, AvdDevice):
            return self._resolve_avd(lifecycle, device_conf, impl_hint=impl_hint)
        if isinstance(lifecycle, PlayCoverDevice):
            return self._resolve_playcover(lifecycle)

        raise ValueError(f'Unknown lifecycle type: {type(lifecycle)}')

    def create_device(
        self,
        resolved: ResolvedHost,
        *,
        impl: str,
        scrcpy_config: 'ScrcpyConfig | None' = None,
        skip_adb_disconnect: bool = False,
    ) -> Device:
        """在已就绪的 host 上创建指定 impl 的 device driver。

        假定 host 已 running（由 :meth:`resolve_host` 保证）。

        :param resolved: :meth:`resolve_host` 的返回结果。
        :param impl: 控制实现，如 ``'auto'`` / ``'nemu_ipc'`` / ``'scrcpy'`` / ``'qemu_grpc'`` / ``'playcover'``。
        :param scrcpy_config: ``impl == 'scrcpy'`` 时使用的配置；``None`` 表示按主屏构造。
            外部虚拟屏场景下由 :meth:`create_device_for_current_config` 持有该对象引用，
            在本方法完成 adb 连接后写入 ``display_id``（session 到 ``start()`` 才读取）。
        :param skip_adb_disconnect: 跳过 ``adb disconnect``，仅在外部虚拟屏场景使用。
            ``connect_adb`` 默认会先 ``adb disconnect``，这会打断常驻外部 scrcpy 的连接。
            此时绕开 host 的 ``create_device`` 重写直接调用 mixin，``connect`` 会按 host
            是否有 ``adb_port`` 决定：USB host 无端口，必须一并关闭 ``connect``。
        :return: 已构造、尚未 ``start()`` 的设备实例。
        :raises ValueError: ``impl`` 未知时。
        :raises FileNotFoundError: scrcpy jar 资源缺失时。
        """
        if impl == 'playcover':
            if not isinstance(resolved.host, PlaycoverApp):
                raise RuntimeError(
                    'PlayCover lifecycle resolved to a non-PlaycoverApp host.'
                )
            return resolved.host.create_device()

        if impl == 'qemu_grpc':
            from iaa.application.service.qemu_grpc import create_qemu_grpc_device

            if not isinstance(resolved.host, AvdInstance):
                raise RuntimeError('qemu_grpc requires an AvdInstance host.')
            return create_qemu_grpc_device(resolved.host)

        from kotonebot.client.host import AdbHostConfig
        from kotonebot.client.host.protocol import MaaAdbHostConfig

        host = cast(Instance[Any], resolved.host)
        if impl == 'auto':
            # 自动：交由 Maa ADB 后端。screencap_methods / input_methods 留空，
            # 由 MaaToolkit 按模拟器类型与内核协商结果自动挑选最优组合。
            return host.create_device('maa_adb', MaaAdbHostConfig())
        if impl == 'nemu_ipc':
            # Maa ADB 的 EmulatorExtras（MuMu external_renderer_ipc）。
            return host.create_device('maa_adb', mumu_maa_adb_config())
        if impl == 'scrcpy':
            if scrcpy_config is None:
                scrcpy_config = self._build_scrcpy_config(AdbHostConfig(), None)
            if skip_adb_disconnect:
                # host.create_device 的 connect_adb 默认 disconnect=True，会先执行
                # adb disconnect 打断外部 scrcpy 的常驻连接。直接调用 mixin 以关掉它，
                # 仍保留 connect 确保设备可达。scrcpy recipe 下各 host 的重写本来就只是
                # 转调该 mixin，故等价。
                #
                # 但 connect 必须按 host 是否具备 adb_port 决定：USB host 只有 adb_serial，
                # 没有 ip:port 供 adb connect 使用，kotonebot 的 _adb_target 会拒绝任何
                # connect/disconnect=True 并抛 ValueError("adb_port is required ...")。
                # 各 host 的 create_device 重写正是为此把 USB 的 connect 关掉；本分支绕过了
                # 重写，必须自己复现该判断。USB 的可达性由 connect_adb 的
                # adb wait_for(serial) 保证，不依赖 adb connect。
                from kotonebot.client.host.adb_common import (
                    CommonAdbCreateDeviceMixin,
                )

                return CommonAdbCreateDeviceMixin.create_device(
                    cast(CommonAdbCreateDeviceMixin, host),
                    'scrcpy',
                    scrcpy_config,
                    connect=host.adb_port is not None,
                    disconnect=False,
                )
            return host.create_device('scrcpy', scrcpy_config)

        raise ValueError(f'Unknown control implementation: {impl}')

    def create_device_for_current_config(
        self, *, impl: str | None = None
    ) -> tuple[ResolvedHost, Device]:
        """scheduler 便捷入口：从当前 config 读取并创建。

        .. NOTE::
            需要和任务执行在同一个线程中调用。

        :param impl: 控制实现；默认取 ``config.device.control_impl``。
        :return: ``(resolved, device)`` 元组，其中 ``resolved.stop_callback`` 供调用方写入 ``_stop_lifecycle``。
        :raises UserFriendlyError: 设备未运行、游戏未安装、类型不兼容或配置无效时。
        :raises ValueError: lifecycle 类型未知或 impl 不支持当前 lifecycle 时。
        :raises RuntimeError: host 查询失败或 MuMu 应用保活冲突时。
        """
        conf = self._config.conf
        impl = impl or conf.device.control_impl
        resolved = self.resolve_host(conf.device, impl_hint=impl)
        # 必须在 resolve_host 之后：模拟器可能刚由 check_and_start 拉起，设备在线后
        # serial 才有效、才能查包。又必须在创建设备 / 拉起外部 scrcpy 之前，避免游戏
        # 未安装时仍走完整个启动链，最后静默等首帧直到 180 秒超时。
        # self._ensure_game_installed(resolved)

        scrcpy_config = None
        if impl == 'scrcpy':
            from kotonebot.client.host import AdbHostConfig

            # 必须先创建 device：create_device 内部的 connect_adb 会执行
            # adb disconnect/connect，若发生在外部 scrcpy 启动之后会打断它的连接，
            # 连带销毁它创建的虚拟屏，导致内部会话报 "Display N not found"。
            scrcpy_config = self._build_scrcpy_config(AdbHostConfig(), None)

        use_virtual_display = impl == 'scrcpy' and conf.device.scrcpy_virtual_display
        device = self.create_device(
            resolved,
            impl=impl,
            scrcpy_config=scrcpy_config,
            skip_adb_disconnect=use_virtual_display,
        )

        if scrcpy_config is not None and use_virtual_display:
            # 虚拟屏只能由外部 scrcpy.exe 创建；内部会话只按 id 附加，绝不自建。
            # scrcpy 走 ADB，PlayCover 不会进入此分支；排除后 host 收窄为 Instance。
            host = resolved.host
            if isinstance(host, PlaycoverApp):
                raise UserFriendlyError('scrcpy 虚拟屏不支持 PlayCover 设备。')
            display_id = self._external_scrcpy.ensure_ready(self._host_serial(host))
            # session 在 start() 时才读取 config，此处注入即可生效。
            scrcpy_config.display_id = display_id

        return resolved, device

    @staticmethod
    def _host_serial(host: Instance[Any]) -> str:
        """从已解析的 ADB host 取 serial，供外部 scrcpy 的 ``-s`` 使用。

        与 kotonebot ``CommonAdbCreateDeviceMixin._adb_target`` 的取值规则保持一致，
        保证内部会话与外部 exe 连到同一台设备。

        :param host: :meth:`resolve_host` 解析出的 ADB host / instance。
        :return: 设备 serial。
        :raises UserFriendlyError: host 没有可用的 adb serial 时。
        """
        if host.adb_port is not None:
            addr = f'{host.adb_ip}:{host.adb_port}'
            return host.adb_serial or host.adb_name or addr
        if host.adb_serial is None:
            raise UserFriendlyError('无法解析设备序列号，无法启动外部 scrcpy 虚拟屏。')
        return host.adb_serial

    def _ensure_game_installed(self, resolved: ResolvedHost) -> None:
        """启动设备前确认当前服务器对应的游戏包已安装在目标设备上。

        ``--start-app`` 找不到包时虚拟屏不会产生任何画面帧：外部 scrcpy 窗口
        保持隐藏（首帧前 ``SDL_WINDOW_HIDDEN``），内部会话等首帧直到 180 秒超时。
        提前校验把这种静默失败转换成明确提示。

        .. NOTE::
            需要在 :meth:`resolve_host` 之后调用，此时设备已在线、serial 有效。

        :param resolved: :meth:`resolve_host` 的结果，用于取得目标设备 serial。
        :raises UserFriendlyError: 游戏未安装、无法解析 serial 或检查本身失败时。
        """
        # PlayCover 不走 ADB，且 _resolve_playcover 已按 bundle_id 确认应用存在。
        if isinstance(resolved.host, PlaycoverApp):
            return

        conf = self._config.conf
        if not conf.device.check_game_installed:
            return

        server = conf.game.server
        package = package_by_server(server)
        # 复用 _host_serial：与内部 adb 连接、外部 scrcpy 的 -s 取同一台设备。
        serial = self._host_serial(cast(Instance[Any], resolved.host))
        try:
            from adbutils import adb  # noqa: PLC0415

            output = adb.device(serial=serial).shell(['pm', 'path', package])
        except Exception as exc:  # noqa: BLE001
            raise UserFriendlyError(
                f'无法检查游戏安装状态（设备 {serial}）：{exc}'
            ) from exc
        if str(output).strip().startswith('package:'):
            return

        raise UserFriendlyError(
            f'设备上未安装当前服务器（{server}）对应的游戏：{package}。\n'
            '请安装该版本，或在设置中切换到与设备上已安装版本一致的服务器。\n'
        )

    def _not_running_message(
        self,
        *,
        host_name: str,
        instance_id: str | None = None,
    ) -> str:
        label = host_name
        if instance_id is not None:
            label = f'{host_name}（实例 {instance_id}）'
        return (
            f'模拟器 {label} 未运行。'
            '请手动启动模拟器，或在设备设置中勾选「检测并自动启动」。'
        )

    def _maybe_start(
        self,
        instance: Instance,
        *,
        check_and_start: bool,
    ) -> tuple[bool, Callable[[], None] | None]:
        """启动实例（若需要）。返回 (started_by_us, stop_callback)。"""
        if check_and_start and not instance.running():
            logger.info('Device is not running, starting: %s', instance)
            instance.start()
            instance.wait_available()
            return True, instance.stop
        return False, None

    def _require_running(
        self,
        instance: Instance,
        *,
        host_name: str,
        instance_id: str | None = None,
    ) -> None:
        if not instance.running():
            raise UserFriendlyError(
                self._not_running_message(
                    host_name=host_name,
                    instance_id=instance_id,
                )
            )

    def _resolve_mumu_instance(
        self,
        host_cls: type[HostProtocol],
        host_name: str,
        instance_id: str | None,
    ) -> Instance:
        from kotonebot.client.host import Mumu12V5Host

        def _check_keptlive(id: str) -> None:
            if host_cls is Mumu12V5Host and host_cls.check_app_keptlive(id):
                raise RuntimeError(
                    '检测到当前模拟器 MuMu 12 已开启"应用保活"功能。\n'
                    '请前往 MuMu 模拟器设置 → 其他 → 后台挂机时保活运行 中关闭，然后重新尝试。'
                )

        if instance_id is not None:
            instance = host_cls.query(id=instance_id)
            if instance is None:
                raise RuntimeError(f'{host_name} instance not found: {instance_id}')
            _check_keptlive(instance.id)
            return instance

        hosts = host_cls.list()
        if not hosts:
            raise RuntimeError(f'No {host_name} host found.')
        _check_keptlive(hosts[0].id)
        return hosts[0]

    def _resolve_mumu(
        self,
        lifecycle: MuMuDevice,
        *,
        impl_hint: str,
    ) -> ResolvedHost:
        from kotonebot.client.host import Mumu12Host, Mumu12V5Host

        host_cls = Mumu12Host if lifecycle.type == 'mumu' else Mumu12V5Host
        host_name = 'MuMu' if lifecycle.type == 'mumu' else 'MuMu v5'
        host = self._resolve_mumu_instance(host_cls, host_name, lifecycle.instance_id)

        started_by_us, stop_callback = self._maybe_start(
            host,
            check_and_start=lifecycle.check_and_start,
        )
        if not started_by_us:
            self._require_running(
                host,
                host_name=host_name,
                instance_id=lifecycle.instance_id,
            )

        if impl_hint == 'nemu_ipc':
            pass  # nemu_ipc 由 Maa ADB EmulatorExtras 实现，支持 MuMu
        elif impl_hint in ('auto', 'scrcpy'):
            pass
        else:
            raise ValueError(f'Unknown control implementation: {impl_hint}')

        return ResolvedHost(
            host=host,
            started_by_us=started_by_us,
            stop_callback=stop_callback,
            impl=impl_hint,
        )

    def _resolve_custom(
        self,
        lifecycle: CustomDevice,
        connection,
        *,
        impl_hint: str,
    ) -> ResolvedHost:
        start_command = (lifecycle.start_command or '').strip()
        if not start_command:
            raise ValueError('自定义设备的启动命令不能为空。')

        if isinstance(connection, TcpConnection):
            if connection.run_adb_connect and connection.port is None:
                raise ValueError('TCP 连接已启用 adb connect，但未填写端口。')
            adb_ip = connection.ip
            adb_port = connection.port if connection.run_adb_connect else None
            device_serial = (connection.device_serial or '').strip() or None
            run_adb_connect = connection.run_adb_connect
        elif isinstance(connection, UsbConnection):
            adb_ip = '127.0.0.1'
            adb_port = None
            device_serial = (connection.device_serial or '').strip() or None
            run_adb_connect = False
            if not device_serial:
                raise ValueError('USB 连接模式下，自定义设备需要填写设备序列号。')
        else:
            raise ValueError(
                '自定义设备不支持自动连接（auto）模式，请选择 USB 或 TCP。'
            )

        custom_instance = CustomEmulatorInstance(
            adb_ip=adb_ip,
            adb_port=adb_port,
            device_serial=device_serial,
            run_adb_connect=run_adb_connect,
            wait_start_command=lifecycle.wait_start_command,
            start_command=start_command,
            stop_command=(lifecycle.stop_command or '').strip(),
            running_command=(lifecycle.running_command or '').strip(),
        )

        started_by_us, stop_callback = self._maybe_start(
            custom_instance,
            check_and_start=lifecycle.check_and_start,
        )

        if impl_hint == 'nemu_ipc':
            raise UserFriendlyError(
                "'nemu_ipc' 控制方式仅支持 MuMu 模拟器，不支持自定义设备。请在设备设置中更换控制方式。"
            )

        return ResolvedHost(
            host=custom_instance,
            started_by_us=started_by_us,
            stop_callback=stop_callback,
            impl=impl_hint,
        )

    def _resolve_no_device(
        self,
        connection,
        *,
        impl_hint: str,
    ) -> ResolvedHost:
        from kotonebot.client.host import PhysicalAndroidHost

        if isinstance(connection, UsbConnection):
            adb_serial = (connection.device_serial or '').strip()
            if not adb_serial:
                devices = PhysicalAndroidHost.list()
                if not devices:
                    raise UserFriendlyError('未找到任何 USB 设备，请连接设备后重试。')
                host = devices[0]
                logger.info('自动选择 USB 设备: %s', host.id)
            else:
                host = PhysicalAndroidHost.query(id=adb_serial)
                if host is None:
                    raise UserFriendlyError(
                        f'找不到 ADB USB 设备：{adb_serial}。请确认设备已连接并授权 ADB 调试。'
                    )
            if not host.running():
                raise UserFriendlyError(f'ADB USB 设备不可用: {host.id}')
            if impl_hint == 'nemu_ipc':
                raise UserFriendlyError(
                    "'nemu_ipc' 控制方式仅支持 MuMu 模拟器，不支持物理设备。请在设备设置中更换控制方式。"
                )
            return ResolvedHost(
                host=host,
                started_by_us=False,
                stop_callback=None,
                impl=impl_hint,
            )

        if isinstance(connection, TcpConnection):
            if connection.port is None:
                raise UserFriendlyError('TCP 连接需要填写端口。')
            tcp_instance = CustomEmulatorInstance(
                adb_ip=connection.ip,
                adb_port=connection.port,
                device_serial=(connection.device_serial or '').strip() or None,
                run_adb_connect=connection.run_adb_connect,
                wait_start_command=False,
                start_command='',
                stop_command='',
                running_command='',
            )
            if impl_hint == 'nemu_ipc':
                raise UserFriendlyError(
                    "'nemu_ipc' 控制方式仅支持 MuMu 模拟器，不支持物理设备。请在设备设置中更换控制方式。"
                )
            return ResolvedHost(
                host=tcp_instance,
                started_by_us=False,
                stop_callback=None,
                impl=impl_hint,
            )

        raise UserFriendlyError(
            '设备类型为"无"时，连接方式不能为自动，请选择 USB 或 TCP。'
        )

    def _resolve_avd(
        self,
        lifecycle: AvdDevice,
        device_conf: DeviceConfig,
        *,
        impl_hint: str,
    ) -> ResolvedHost:
        from iaa.application.service.avd import AvdHost

        avd_host = AvdHost(sdk_path=lifecycle.sdk_path)
        if lifecycle.avd_name:
            avd_instance = avd_host.query(lifecycle.avd_name)
            if avd_instance is None:
                raise RuntimeError(f'未找到 AVD："{lifecycle.avd_name}"')
        else:
            instances = avd_host.list()
            if not instances:
                raise RuntimeError('未找到任何 AVD，请先通过 Android Studio 创建 AVD。')
            avd_instance = instances[0]

        # AVD + qemu_grpc：impl 信息泄漏进 lifecycle 解析的唯一例外。
        avd_instance._extra_args = (
            lifecycle.extra_args.split() if lifecycle.extra_args.strip() else []
        )

        # qemu_grpc 需要 AVD 以 -grpc <port> 启动；若用户未在 extra_args 中指定则注入默认端口。
        if impl_hint == 'qemu_grpc' and '-grpc' not in avd_instance._extra_args:
            avd_instance._extra_args += ['-grpc', '8554']
        # emulator 的 gRPC 服务默认拒绝所有未鉴权请求（streamScreenshot/sendTouch
        # 均在 allowlist 的 protected 列表中），需要显式启用 -grpc-use-token，
        # 配合 qemu_grpc.py 从 discovery 文件读取明文 token 并附加到每次调用。
        # 若用户已自行配置了 -grpc-use-token/-grpc-use-jwt 则尊重其选择。
        if impl_hint == 'qemu_grpc' and not any(
            a.startswith('-grpc-use-') for a in avd_instance._extra_args
        ):
            avd_instance._extra_args += ['-grpc-use-token']

        started_by_us, stop_callback = self._maybe_start(
            avd_instance,
            check_and_start=lifecycle.check_and_start,
        )

        if impl_hint == 'nemu_ipc':
            raise UserFriendlyError(
                "'nemu_ipc' 控制方式仅支持 MuMu 模拟器，不支持 AVD。请在设备设置中更换控制方式。"
            )

        return ResolvedHost(
            host=avd_instance,
            started_by_us=started_by_us,
            stop_callback=stop_callback,
            impl=impl_hint,
        )

    def _resolve_playcover(
        self,
        lifecycle: PlayCoverDevice,
    ) -> ResolvedHost:
        from kotonebot.client.playcover import Playcover
        from iaa.definitions.consts import bundle_id_by_server

        bundle_id = bundle_id_by_server(self._config.conf.game.server)
        app = Playcover.find(bundle_id)
        if app is None:
            raise ValueError(f'未找到 PlayCover 应用：{bundle_id}')

        started_by_us = False
        stop_callback = None
        if lifecycle.check_and_start and not app.running():
            logger.info('PlayCover app not running, launching: %s', bundle_id)
            app.launch()
            app.wait_available(timeout=60)
            started_by_us = True
            stop_callback = app.terminate

        if not app.running():
            raise RuntimeError(
                '游戏未在运行。请启动游戏，或在配置里启用「检查并启动」。'
            )

        return ResolvedHost(
            host=app,
            started_by_us=started_by_us,
            stop_callback=stop_callback,
            impl='playcover',
        )

    @staticmethod
    def _build_scrcpy_config(
        adb_config: 'AdbHostConfig',
        display_id: int | None,
    ):
        from kotonebot.client.implements.scrcpy import ScrcpyConfig

        jar_path = asset_path('scrcpy.jar')
        if not os.path.isfile(jar_path):
            raise FileNotFoundError(f'Scrcpy jar not found: {jar_path}')

        return ScrcpyConfig(
            timeout=adb_config.timeout,
            server_jar_path=jar_path,
            server_version=_SCRCPY_BUNDLED_VERSION,
            display_id=display_id,
            virtual_display=None,
        )
