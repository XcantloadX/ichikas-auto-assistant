import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from iaa.application.qt.controllers.settings_controller import SettingsController
from iaa.config.base import IaaConfig


def make_conf() -> IaaConfig:
    return IaaConfig.model_validate(
        {
            'version': 1,
            'name': 'test',
            'description': 'test',
            'game': {
                'server': 'jp',
                'link_account': 'google',
            },
            'live': {},
        }
    )


def make_config_service(conf: IaaConfig, *, save: Mock | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        conf=conf,
        save=save or Mock(),
        save_shared=Mock(),
        current_config_name='test',
        shared=SimpleNamespace(telemetry=SimpleNamespace(sentry=None)),
    )


class SettingsControllerTests(unittest.TestCase):
    def _controller(self, *, language: str = 'zh_CN'):
        conf = make_conf()
        service = SimpleNamespace(config=make_config_service(conf, save=Mock()))
        controller = SettingsController(service, get_language=lambda: language)
        return controller, service

    def test_save_forces_tw_link_account_to_no(self) -> None:
        controller, service = self._controller()
        controller.setField('game.server', 'tw')
        controller.setField('game.link_account', 'google_play')

        self.assertTrue(controller.save())
        self.assertEqual(service.config.conf.game.server, 'tw')
        self.assertEqual(service.config.conf.game.link_account, 'no')
        service.config.save.assert_called_once()

    def test_draft_view_and_discard(self) -> None:
        controller, _ = self._controller()
        controller.setField('game.server', 'tw')

        self.assertEqual(controller.config['game']['server'], 'tw')
        self.assertTrue(controller.isDirty())
        self.assertTrue(controller.discard())
        self.assertFalse(controller.isDirty())
        self.assertEqual(controller.config['game']['server'], 'jp')

    def test_normalize_no_longer_writes_resolution_method(self) -> None:
        controller, _ = self._controller()
        merged = controller._normalize(
            {
                'device': {
                    'control_impl': 'qemu_grpc',
                    'lifecycle': {'type': 'avd'},
                    'connection': {'type': 'auto'},
                },
                'game': {'server': 'jp', 'link_account': 'no'},
            }
        )
        self.assertNotIn('resolution_method', merged['device'])

    def test_server_options_use_injected_language(self) -> None:
        controller, _ = self._controller(language='en_US')
        servers = json.loads(controller.serverOptionsJson())
        self.assertEqual(servers[0], {'value': 'jp', 'label': 'JP'})


if __name__ == '__main__':
    unittest.main()
