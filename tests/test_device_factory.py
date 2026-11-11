import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from kotonebot.client.host import AdbHostConfig
from kotonebot.client.host.adb_common import (
    AdbTargetUsb,
    CommonAdbCreateDeviceMixin,
)

from iaa.application.service.device_factory import DeviceFactory
from iaa.config.base import IaaConfig


class DeviceFactoryTests(unittest.TestCase):
    def _factory_for(self, device_payload: dict, *, server: str = 'jp') -> DeviceFactory:
        conf = IaaConfig.model_validate(
            {
                'version': 1,
                'name': 'test',
                'description': 'test',
                'device': device_payload,
                'game': {'server': server, 'link_account': 'no'},
            }
        )
        return DeviceFactory(SimpleNamespace(conf=conf))

    def test_check_and_start_starts_custom_emulator(self) -> None:
        factory = self._factory_for(
            {
                'lifecycle': {
                    'type': 'custom',
                    'start_command': 'echo start',
                    'check_and_start': True,
                },
                'connection': {
                    'type': 'tcp',
                    'ip': '127.0.0.1',
                    'port': 5555,
                },
                'control_impl': 'scrcpy',
            }
        )
        mock_host = MagicMock()
        mock_host.running.return_value = False
        mock_host.stop = MagicMock()

        with patch(
            'iaa.application.service.device_factory.CustomEmulatorInstance',
            return_value=mock_host,
        ):
            resolved = factory.resolve_host(
                factory._config.conf.device,
                impl_hint='scrcpy',
            )

        mock_host.start.assert_called_once()
        mock_host.wait_available.assert_called_once()
        self.assertTrue(resolved.started_by_us)
        self.assertIs(resolved.stop_callback, mock_host.stop)

    def test_create_device_for_current_config_returns_device(self) -> None:
        factory = self._factory_for(
            {
                'lifecycle': {
                    'type': 'custom',
                    'start_command': 'echo start',
                },
                'connection': {
                    'type': 'tcp',
                    'ip': '127.0.0.1',
                    'port': 5555,
                },
                'control_impl': 'scrcpy',
            }
        )
        fake_device = MagicMock()
        mock_host = MagicMock()
        mock_host.running.return_value = True
        mock_host.create_device.return_value = fake_device

        with (
            patch.dict(sys.modules, {'av': MagicMock()}),
            patch('iaa.application.service.device_factory.asset_path', return_value=r'E:\repo\assets\scrcpy.jar'),
            patch('iaa.application.service.device_factory.os.path.isfile', return_value=True),
            patch(
                'iaa.application.service.device_factory.CustomEmulatorInstance',
                return_value=mock_host,
            ),
        ):
            resolved, device = factory.create_device_for_current_config()

        self.assertIs(device, fake_device)
        self.assertFalse(resolved.started_by_us)
        mock_host.create_device.assert_called_once()

    def test_build_scrcpy_config_attaches_display_id(self) -> None:
        """内部会话只按 id 附加，绝不构造 virtual_display。"""
        factory = self._factory_for(
            {
                'lifecycle': {'type': 'custom', 'start_command': 'echo start'},
                'connection': {'type': 'tcp', 'ip': '127.0.0.1', 'port': 5555},
                'control_impl': 'scrcpy',
            }
        )
        with (
            patch('iaa.application.service.device_factory.asset_path', return_value=r'E:\repo\assets\scrcpy.jar'),
            patch('iaa.application.service.device_factory.os.path.isfile', return_value=True),
        ):
            config = factory._build_scrcpy_config(AdbHostConfig(), 14)
        self.assertEqual(config.display_id, 14)
        self.assertIsNone(config.virtual_display)

    def test_build_scrcpy_config_without_virtual_display(self) -> None:
        factory = self._factory_for(
            {
                'lifecycle': {'type': 'custom', 'start_command': 'echo start'},
                'connection': {'type': 'tcp', 'ip': '127.0.0.1', 'port': 5555},
                'control_impl': 'scrcpy',
            }
        )
        with (
            patch('iaa.application.service.device_factory.asset_path', return_value=r'E:\repo\assets\scrcpy.jar'),
            patch('iaa.application.service.device_factory.os.path.isfile', return_value=True),
        ):
            config = factory._build_scrcpy_config(AdbHostConfig(), None)
        self.assertIsNone(config.display_id)
        self.assertIsNone(config.virtual_display)

    def test_virtual_display_uses_external_display_id(self) -> None:
        factory = self._factory_for(
            {
                'lifecycle': {
                    'type': 'custom',
                    'start_command': 'echo start',
                },
                'connection': {
                    'type': 'tcp',
                    'ip': '127.0.0.1',
                    'port': 5555,
                },
                'control_impl': 'scrcpy',
                'scrcpy_virtual_display': True,
            }
        )
        fake_device = MagicMock()
        mock_host = MagicMock()
        mock_host.running.return_value = True
        # TCP host：有 adb_port，虚拟屏路径仍需 adb connect 保证设备可达。
        mock_host.adb_port = 5555
        mock_host.adb_serial = 'emulator-5554'
        calls: list[tuple] = []

        def fake_create_device(host, recipe, config, *, connect=True, disconnect=True):
            calls.append(('create_device', connect, disconnect))
            return fake_device

        def fake_ensure_ready(serial):
            calls.append(('ensure_ready', serial))
            return 14

        with (
            patch.dict(sys.modules, {'av': MagicMock()}),
            patch('iaa.application.service.device_factory.asset_path', return_value=r'E:\repo\assets\scrcpy.jar'),
            patch('iaa.application.service.device_factory.os.path.isfile', return_value=True),
            patch('iaa.application.service.device_factory.CustomEmulatorInstance', return_value=mock_host),
            patch(
                'kotonebot.client.host.adb_common.CommonAdbCreateDeviceMixin.create_device',
                side_effect=fake_create_device,
            ) as mixin_create,
            patch.object(factory._external_scrcpy, 'ensure_ready', side_effect=fake_ensure_ready),
        ):
            _, device = factory.create_device_for_current_config()

        self.assertIs(device, fake_device)
        # 必须先完成 adb 连接再启动外部 scrcpy，否则 connect_adb 的
        # adb disconnect 会打断常驻外部进程的连接、连带销毁虚拟屏。
        self.assertEqual(calls[0][0], 'create_device')
        self.assertEqual(calls[1], ('ensure_ready', 'emulator-5554'))
        # TCP host 有 adb_port：关掉 disconnect、保留 connect，保证常驻连接不被打断且设备可达。
        self.assertEqual(calls[0][1:], (True, False))
        scrcpy_config = mixin_create.call_args.args[2]
        self.assertEqual(scrcpy_config.display_id, 14)
        self.assertIsNone(scrcpy_config.virtual_display)

    def test_virtual_display_usb_host_skips_adb_connect(self) -> None:
        """USB host 无 adb_port：虚拟屏路径必须同时关掉 connect 与 disconnect。

        回归：此前该分支硬编码 ``connect=True``，绕过 host 的 ``create_device``
        重写，导致 kotonebot 的 ``_adb_target`` 抛
        ``ValueError: adb_port is required when connect/disconnect is enabled``。
        """
        factory = self._factory_for(
            {
                'lifecycle': {
                    'type': 'custom',
                    'start_command': 'echo start',
                },
                'connection': {'type': 'usb', 'device_serial': 'ABC123'},
                'control_impl': 'scrcpy',
                'scrcpy_virtual_display': True,
            }
        )
        fake_device = MagicMock()
        mock_host = MagicMock()
        mock_host.running.return_value = True
        mock_host.adb_port = None
        mock_host.adb_serial = 'ABC123'

        with (
            patch.dict(sys.modules, {'av': MagicMock()}),
            patch('iaa.application.service.device_factory.asset_path', return_value=r'E:\repo\assets\scrcpy.jar'),
            patch('iaa.application.service.device_factory.os.path.isfile', return_value=True),
            patch('iaa.application.service.device_factory.CustomEmulatorInstance', return_value=mock_host),
            patch(
                'kotonebot.client.host.adb_common.CommonAdbCreateDeviceMixin.create_device',
                return_value=fake_device,
            ) as mixin_create,
            patch.object(factory._external_scrcpy, 'ensure_ready', return_value=14) as ensure_ready,
        ):
            _, device = factory.create_device_for_current_config()

        self.assertIs(device, fake_device)
        self.assertEqual(mixin_create.call_args.kwargs['connect'], False)
        self.assertEqual(mixin_create.call_args.kwargs['disconnect'], False)
        ensure_ready.assert_called_once_with('ABC123')
        scrcpy_config = mixin_create.call_args.args[2]
        self.assertEqual(scrcpy_config.display_id, 14)

        # 固化 kotonebot 侧约束：只有 adb_serial 的 USB host 拒绝任何 connect/disconnect，
        # 而关闭后返回纯 USB target（可达性由 connect_adb 的 wait_for(serial) 保证）。
        usb_host = SimpleNamespace(
            adb_port=None,
            adb_ip='127.0.0.1',
            adb_name=None,
            adb_serial='ABC123',
        )
        target = CommonAdbCreateDeviceMixin._adb_target(
            usb_host, 180, connect=False, disconnect=False
        )
        self.assertIsInstance(target, AdbTargetUsb)
        self.assertEqual(target.serial, 'ABC123')
        with self.assertRaisesRegex(ValueError, 'adb_port is required'):
            CommonAdbCreateDeviceMixin._adb_target(
                usb_host, 180, connect=True, disconnect=False
            )


if __name__ == '__main__':
    unittest.main()
