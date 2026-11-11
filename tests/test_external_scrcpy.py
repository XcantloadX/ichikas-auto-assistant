import queue
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from kotonebot.errors import UserFriendlyError

from iaa.application.service.external_scrcpy import ExternalScrcpyManager


class _FakeStdout:
    """可控 stdout：队列为空时 readline 阻塞，close 后返回 b'' 结束迭代。"""

    def __init__(self) -> None:
        self._queue: queue.Queue[bytes] = queue.Queue()
        self._closed = False

    def feed(self, *lines: str) -> None:
        for line in lines:
            self._queue.put(f'{line}\n'.encode())

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._queue.put(b'')

    def readline(self) -> bytes:
        return self._queue.get()


class _FakeProcess:
    def __init__(self, stdout: _FakeStdout) -> None:
        self.stdout = stdout
        self._returncode: int | None = None
        self.terminate_count = 0

    def poll(self) -> int | None:
        return self._returncode

    def exit(self, code: int = 1) -> None:
        self._returncode = code

    def terminate(self) -> None:
        self.terminate_count += 1
        self.stdout.close()


def _config(server: str = 'jp') -> SimpleNamespace:
    return SimpleNamespace(conf=SimpleNamespace(game=SimpleNamespace(server=server)))


class ExternalScrcpyManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._feed_lines: list[str] = []
        self._close_after_feed = False
        self._exit_code: int | None = None
        self._processes: list[_FakeProcess] = []

        self._popen_patcher = patch(
            'iaa.application.service.external_scrcpy.subprocess.Popen',
            side_effect=self._popen,
        )
        # Windows 上 sys.platform 本就是 win32；显式 patch 让测试可跨平台运行。
        self._platform_patcher = patch.object(sys, 'platform', 'win32')
        self._popen_mock = self._popen_patcher.start()
        self._platform_patcher.start()
        self.addCleanup(self._popen_patcher.stop)
        self.addCleanup(self._platform_patcher.stop)

    def _popen(self, command, **kwargs) -> _FakeProcess:
        stdout = _FakeStdout()
        stdout.feed(*self._feed_lines)
        if self._close_after_feed:
            stdout.close()
        process = _FakeProcess(stdout)
        if self._exit_code is not None:
            process.exit(self._exit_code)
        self._processes.append(process)
        return process

    def _manager(
        self, *, timeout: float = 1.0, server: str = 'jp'
    ) -> ExternalScrcpyManager:
        # exe_path 指向真实存在的测试文件，绕过 os.path.isfile 检查。
        return ExternalScrcpyManager(
            _config(server), exe_path=__file__, timeout=timeout
        )

    def test_parses_new_display_id(self) -> None:
        self._feed_lines = ['[server] INFO: New display: 1280x720/320 (id=14)']

        manager = self._manager()
        self.assertEqual(manager.ensure_ready('emulator-5554'), 14)

    def test_command_contains_required_arguments_and_no_env(self) -> None:
        self._feed_lines = ['[server] INFO: New display: 1280x720/320 (id=7)']
        manager = self._manager()
        manager.ensure_ready('emulator-5554')

        command = self._popen_mock.call_args.args[0]
        self.assertIn('-s', command)
        self.assertIn('emulator-5554', command)
        self.assertIn('--new-display=1280x720', command)
        self.assertIn('--no-vd-system-decorations', command)
        self.assertIn('--start-app=com.sega.pjsekai', command)

        kwargs = self._popen_mock.call_args.kwargs
        self.assertNotIn('env', kwargs)
        self.assertIs(kwargs['stdout'], subprocess.PIPE)
        self.assertIs(kwargs['stderr'], subprocess.STDOUT)

    def test_start_app_follows_game_server(self) -> None:
        self._feed_lines = ['[server] INFO: New display: 1280x720/320 (id=7)']
        manager = self._manager(server='cn')
        manager.ensure_ready('emulator-5554')

        command = self._popen_mock.call_args.args[0]
        self.assertIn('--start-app=com.hermes.mk', command)

    def test_timeout_fails_with_collected_output(self) -> None:
        self._feed_lines = ['[server] INFO: Device connected']
        manager = self._manager(timeout=0.1)

        with self.assertRaises(UserFriendlyError) as ctx:
            manager.ensure_ready('emulator-5554')
        self.assertIn('超时', str(ctx.exception))
        self.assertIn('Device connected', str(ctx.exception))

    def test_process_exits_early_fails_with_stdout(self) -> None:
        self._feed_lines = [
            '[server] INFO: New display: 1280x720/320 (id=14)',
            '[server] ERROR: server exited',
        ]
        self._close_after_feed = True
        self._exit_code = 1
        manager = self._manager()

        with self.assertRaises(UserFriendlyError) as ctx:
            manager.ensure_ready('emulator-5554')
        self.assertIn('提前退出', str(ctx.exception))
        self.assertIn('server exited', str(ctx.exception))

    def test_process_exits_without_id_reports_early_exit(self) -> None:
        # 实测场景：scrcpy server 启动失败（设备系统服务未就绪），
        # stdout 结束但从未输出 New display，应报「提前退出」而非「解析不到 id」。
        self._feed_lines = ['[server] ERROR: Could not retrieve device information']
        self._close_after_feed = True
        self._exit_code = 1
        manager = self._manager()

        with self.assertRaises(UserFriendlyError) as ctx:
            manager.ensure_ready('emulator-5554')
        self.assertIn('提前退出', str(ctx.exception))
        self.assertIn('Could not retrieve device information', str(ctx.exception))

    def test_missing_id_fails_with_stdout(self) -> None:
        self._feed_lines = ['[server] INFO: no display here']
        self._close_after_feed = True
        manager = self._manager()

        with self.assertRaises(UserFriendlyError) as ctx:
            manager.ensure_ready('emulator-5554')
        self.assertIn('虚拟屏 display id', str(ctx.exception))
        self.assertIn('no display here', str(ctx.exception))

    def test_ensure_ready_is_idempotent_and_restarts_after_exit(self) -> None:
        self._feed_lines = ['[server] INFO: New display: 1280x720/320 (id=14)']
        manager = self._manager()

        self.assertEqual(manager.ensure_ready('emulator-5554'), 14)
        self.assertEqual(manager.ensure_ready('emulator-5554'), 14)
        self.assertEqual(self._popen_mock.call_count, 1)

        # 进程退出后再次调用应重新拉起，并使用新的 display id。
        self._processes[0].exit(1)
        self._feed_lines = ['[server] INFO: New display: 1280x720/320 (id=15)']
        self.assertEqual(manager.ensure_ready('emulator-5554'), 15)
        self.assertEqual(self._popen_mock.call_count, 2)

    def test_non_windows_platform_fails(self) -> None:
        with patch.object(sys, 'platform', 'linux'):
            manager = self._manager()
            with self.assertRaises(UserFriendlyError):
                manager.ensure_ready('emulator-5554')
        self._popen_mock.assert_not_called()

    def test_missing_exe_fails(self) -> None:
        manager = ExternalScrcpyManager(
            _config(), exe_path=r'C:\definitely\missing\scrcpy.exe'
        )
        with self.assertRaises(UserFriendlyError) as ctx:
            manager.ensure_ready('emulator-5554')
        self.assertIn('未找到', str(ctx.exception))
        self._popen_mock.assert_not_called()

    def test_terminate_stops_process_and_clears_cache(self) -> None:
        self._feed_lines = ['[server] INFO: New display: 1280x720/320 (id=14)']
        manager = self._manager()
        manager.ensure_ready('emulator-5554')

        manager.terminate()

        self.assertEqual(self._processes[0].terminate_count, 1)
        self._feed_lines = ['[server] INFO: New display: 1280x720/320 (id=15)']
        self.assertEqual(manager.ensure_ready('emulator-5554'), 15)
        self.assertEqual(self._popen_mock.call_count, 2)


if __name__ == '__main__':
    unittest.main()
