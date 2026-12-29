import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import sys

from iaa.application.qt.models.mappings import CONTROL_IMPL_DISPLAY_MAP
from iaa.application.service.scheduler import SchedulerService
from iaa.config.base import IaaConfig

from kotonebot.app.progress import MessageRef

from iaa.i18n import RESOLVER


def _conf() -> IaaConfig:
    return IaaConfig.model_validate(
        {
            'version': 1,
            'name': 'test',
            'description': 'test',
            'device': {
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
                'check_game_installed': False,
            },
            'game': {
                'server': 'jp',
                'link_account': 'no',
            },
        }
    )


class ScrcpyIntegrationTests(unittest.TestCase):
    def test_control_impl_maps_include_scrcpy(self):
        label = CONTROL_IMPL_DISPLAY_MAP['scrcpy']
        self.assertIsInstance(label, MessageRef)
        self.assertEqual(RESOLVER.resolve_ref(label, language='zh_CN'), 'Scrcpy')
        self.assertEqual(RESOLVER.resolve_ref(label, language='en_US'), 'Scrcpy')

    def test_config_accepts_scrcpy_control_impl(self):
        conf = _conf()
        self.assertEqual(conf.device.control_impl, 'scrcpy')
        self.assertTrue(conf.device.scrcpy_virtual_display)

    def test_scheduler_builds_scrcpy_device_for_custom_emulator(self):
        conf = _conf()

        iaa_service = SimpleNamespace(
            config=SimpleNamespace(conf=conf, snapshot=lambda: conf),
        )
        scheduler = SchedulerService(iaa_service)

        fake_device = MagicMock()
        fake_kotone_conf = SimpleNamespace(
            loop=SimpleNamespace(loop_callbacks=[]),
            device=SimpleNamespace(default_logic_resolution=None, default_scaler_factory=None),
        )
        mock_host = MagicMock()
        mock_host.running.return_value = True
        mock_host.create_device.return_value = fake_device
        mock_host.adb_port = None
        mock_host.adb_serial = 'emulator-5554'

        with (
            patch.dict(sys.modules, {'av': MagicMock()}),
            patch('iaa.application.service.device_factory.asset_path', return_value=r'E:\repo\assets\scrcpy.jar'),
            patch('iaa.application.service.device_factory.os.path.isfile', return_value=True),
            patch('iaa.application.service.device_factory.CustomEmulatorInstance', return_value=mock_host),
            patch.object(scheduler._device_factory._external_scrcpy, 'ensure_ready', return_value=14),
            patch('iaa.application.service.scheduler.init_config_context'),
            patch('kotonebot.runtime.runtime_config', return_value=fake_kotone_conf),
            patch(
                'kotonebot.client.host.adb_common.CommonAdbCreateDeviceMixin.create_device',
                return_value=fake_device,
            ) as mixin_create,
        ):
            scheduler._create_device()

        self.assertIs(scheduler.device, fake_device)
        mixin_create.assert_called_once()
        scrcpy_config = mixin_create.call_args.args[2]
        self.assertEqual(scrcpy_config.server_jar_path, r'E:\repo\assets\scrcpy.jar')
        self.assertEqual(scrcpy_config.server_version, '3.3.1')
        self.assertEqual(scrcpy_config.display_id, 14)
        self.assertIsNone(scrcpy_config.virtual_display)

    def test_scheduler_stops_device_after_completion(self):
        conf = IaaConfig.model_validate(
            {
                'version': 1,
                'name': 'test',
                'description': 'test',
                'device': {
                    'lifecycle': {'type': 'mumu_v5'},
                    'connection': {'type': 'auto'},
                    'control_impl': 'scrcpy',
                    'scrcpy_virtual_display': True,
                    'stop_on_finish': False,
                },
                'game': {'server': 'jp', 'link_account': 'no'},
                'developer': {'dump_sekai_home_enabled': False, 'sekai_dump_post_process': False, 'screen_recording_enabled': False},
                'scheduler': {'continue_on_error': False},
                'tasks': {},
            }
        )
        iaa_service = SimpleNamespace(
            config=SimpleNamespace(conf=conf, snapshot=lambda: conf),
        )
        scheduler = SchedulerService(iaa_service)
        fake_device = MagicMock()

        def fake_create_device() -> MagicMock:
            scheduler.device = fake_device
            return fake_device

        fake_kotone_conf = SimpleNamespace(
            loop=SimpleNamespace(loop_callbacks=[]),
            device=SimpleNamespace(default_logic_resolution=None, default_scaler_factory=None),
        )
        with (
            patch.object(scheduler, '_create_device', fake_create_device),
            patch.object(scheduler, '_get_enabled_tasks', return_value=()),
            patch('iaa.application.service.scheduler.init_config_context'),
            patch('kotonebot.runtime.runtime_config', return_value=fake_kotone_conf),
        ):
            scheduler.start_regular(run_in_thread=False)

        fake_device.stop.assert_called_once()
        self.assertIsNone(scheduler.device)


if __name__ == '__main__':
    unittest.main()

