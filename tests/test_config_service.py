import tempfile
import unittest
from pathlib import Path

from kotonebot.app.profile import ProfileStore

from iaa.application.service.config_service import ConfigService
from iaa.config.base import IaaConfig
from iaa.config.shared import IaaSharedSettings
from iaa.config.store import create_store
from kotonebot.app.progress import ErrorRef

from iaa.i18n import RESOLVER


class ConfigServiceTests(unittest.TestCase):
    """ConfigService 的档案管理测试。

    每个用例在临时目录下构造独立的 store，不再依赖模块级全局路径。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.conf_dir = Path(self._tmp.name) / 'conf'
        self.store = create_store(self.conf_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def make_service(
        self,
        store: ProfileStore[IaaConfig, IaaSharedSettings] | None = None,
    ) -> ConfigService:
        return ConfigService(store or self.store)

    def profile_path(self, name: str) -> Path:
        return self.conf_dir / f'{name}.json'

    def test_missing_last_used_selects_first_existing_config_and_persists_it(self) -> None:
        self.store.create('zeta')
        self.store.create('alpha')

        service = self.make_service()

        self.assertEqual(service.current_config_name, 'alpha')
        self.assertEqual(self.store.read_shared().profiles.last_used, 'alpha')
        self.assertFalse(self.profile_path('default').exists())

    def test_rename_current_config_updates_current_name_and_last_used(self) -> None:
        self.store.create('alpha')
        service = self.make_service()

        renamed_current = service.rename('alpha', 'beta')

        self.assertTrue(renamed_current)
        self.assertEqual(service.current_config_name, 'beta')
        self.assertEqual(service.conf.name, 'beta')
        self.assertEqual(self.store.read_shared().profiles.last_used, 'beta')
        self.assertFalse(self.profile_path('alpha').exists())
        self.assertTrue(self.profile_path('beta').exists())

    def test_rename_non_current_config_does_not_switch_current_config(self) -> None:
        self.store.create('alpha')
        self.store.create('beta')
        service = self.make_service()
        # 显式切到 alpha 保证 rename 的是非当前配置
        service.switch_config('alpha')

        renamed_current = service.rename('beta', 'gamma')

        self.assertFalse(renamed_current)
        self.assertEqual(service.current_config_name, 'alpha')
        self.assertEqual(self.store.read_shared().profiles.last_used, 'alpha')
        self.assertTrue(self.profile_path('gamma').exists())

    def test_create_switches_to_new_config_and_updates_last_used(self) -> None:
        self.store.create('alpha')
        service = self.make_service()

        service.create('beta')

        self.assertEqual(service.current_config_name, 'beta')
        self.assertEqual(service.conf.name, 'beta')
        self.assertEqual(self.store.read_shared().profiles.last_used, 'beta')
        self.assertTrue(self.profile_path('beta').exists())

    def test_delete_non_current_config_keeps_current_config(self) -> None:
        self.store.create('alpha')
        self.store.create('beta')
        service = self.make_service()

        deleted_current = service.delete('beta')

        self.assertFalse(deleted_current)
        self.assertEqual(service.current_config_name, 'alpha')
        self.assertEqual(self.store.read_shared().profiles.last_used, 'alpha')
        self.assertFalse(self.profile_path('beta').exists())

    def test_delete_current_config_switches_to_remaining_config(self) -> None:
        self.store.create('alpha')
        self.store.create('beta')
        service = self.make_service()
        service.switch_config('beta')

        deleted_current = service.delete('beta')

        self.assertTrue(deleted_current)
        self.assertEqual(service.current_config_name, 'alpha')
        self.assertEqual(service.conf.name, 'alpha')
        self.assertEqual(self.store.read_shared().profiles.last_used, 'alpha')
        self.assertFalse(self.profile_path('beta').exists())

    def test_delete_only_profile_raises(self) -> None:
        self.store.create('alpha')
        service = self.make_service()

        with self.assertRaises(RuntimeError) as ctx:
            service.delete('alpha')
        self.assertIsInstance(ctx.exception.args[0], ErrorRef)
        self.assertEqual(ctx.exception.args[0].key, 'error.config.keep_one_profile')
        self.assertEqual(RESOLVER.resolve_ref(ctx.exception.args[0], language='zh_CN'), '至少需要保留一个配置')
        self.assertEqual(
            RESOLVER.resolve_ref(ctx.exception.args[0], language='en_US'),
            'At least one config must remain',
        )


if __name__ == '__main__':
    unittest.main()

