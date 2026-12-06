"""通知发送的单元测试。"""

import unittest
from unittest.mock import patch

from kotonebot.app.profile import NotifySettings

from iaa.notify import send_notification


class SendNotificationTests(unittest.TestCase):
    """验证系统通知与两类推送渠道的分发。"""

    def test_system_notification_sent(self) -> None:
        config = NotifySettings(system=True, push={'enabled': False})
        with patch('plyer.notification.notify') as mock_notify:
            send_notification('标题', '内容', config)
        mock_notify.assert_called_once_with(title='标题', message='内容')

    def test_system_notification_disabled(self) -> None:
        config = NotifySettings(system=False, push={'enabled': False})
        with patch('plyer.notification.notify') as mock_notify:
            send_notification('标题', '内容', config)
        mock_notify.assert_not_called()

    def test_custom_push_runs_command(self) -> None:
        config = NotifySettings(
            system=False,
            push={'enabled': True, 'data': {'type': 'custom', 'command': 'echo hi'}},
        )
        with patch('iaa.notify.subprocess.Popen') as mock_popen:
            send_notification('标题', '内容', config)
        mock_popen.assert_called_once_with('echo hi', shell=True)

    def test_custom_push_without_command_skips(self) -> None:
        config = NotifySettings(
            system=False,
            push={'enabled': True, 'data': {'type': 'custom', 'command': ''}},
        )
        with patch('iaa.notify.subprocess.Popen') as mock_popen:
            send_notification('标题', '内容', config)
        mock_popen.assert_not_called()

    def test_discord_push_sends_webhook(self) -> None:
        config = NotifySettings(
            system=False,
            push={'enabled': True, 'data': {'type': 'discord', 'webhook_url': 'https://example.com/hook'}},
        )
        with patch('iaa.notify._send_discord') as mock_discord:
            send_notification('标题', '内容', config, type='error')
        mock_discord.assert_called_once_with('https://example.com/hook', '标题', '内容', 'error')

    def test_push_disabled_skips(self) -> None:
        config = NotifySettings(system=False, push={'enabled': False})
        with patch('iaa.notify.subprocess.Popen') as mock_popen, \
                patch('iaa.notify._send_discord') as mock_discord:
            send_notification('标题', '内容', config)
        mock_popen.assert_not_called()
        mock_discord.assert_not_called()


if __name__ == '__main__':
    unittest.main()
