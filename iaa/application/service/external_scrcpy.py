from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import threading
from collections import deque
from typing import Any, NoReturn

from kotonebot.errors import UserFriendlyError

from iaa.definitions.consts import package_by_server
from iaa.utils import asset_path

_VIRTUAL_DISPLAY_SIZE = '1280x720'
_START_TIMEOUT = 15.0
_OUTPUT_MAX_LINES = 200
_OUTPUT_TAIL_LINES = 30
_NEW_DISPLAY_RE = re.compile(r'New display:.+?\(id=(\d+)\)')

logger = logging.getLogger(__name__)


class ExternalScrcpyManager:
    """管理随包分发的外部 ``scrcpy.exe`` 进程，为内部会话提供虚拟屏 display id。

    每个实例对应一个 tab：进程常驻、display id 缓存，多次任务复用同一块虚拟屏。
    虚拟屏的创建与展示完全交给外部 exe；本类只负责启动、解析输出与幂等复用。
    """

    def __init__(
        self,
        config_service: Any,
        *,
        exe_path: str | None = None,
        timeout: float = _START_TIMEOUT,
    ) -> None:
        """创建外部 scrcpy 进程管理器。

        :param config_service: 配置服务，需提供 ``conf.game.server`` 以解析启动包名。
        :param exe_path: ``scrcpy.exe`` 路径；默认取 ``assets/scrcpy/scrcpy.exe``。
        :param timeout: 等待 ``New display: ... (id=N)`` 输出的超时秒数。
        """
        self._config = config_service
        self._exe_path = exe_path or asset_path('scrcpy/scrcpy.exe')
        self._timeout = timeout
        self._process: subprocess.Popen | None = None
        self._display_id: int | None = None
        self._output_lines: deque[str] = deque(maxlen=_OUTPUT_MAX_LINES)
        self._lock = threading.Lock()

    def ensure_ready(self, serial: str) -> int:
        """确保外部 scrcpy 虚拟屏就绪并返回其 display id（幂等）。

        进程仍存活且已缓存 id 时直接返回；否则清理状态并重新启动 exe。
        任何失败都抛 :class:`UserFriendlyError`，绝不回退到应用内建虚拟屏。

        :param serial: 目标设备 serial，取自 ``resolve_host()`` 的解析结果。
        :return: 外部 exe 创建的虚拟屏 display id。
        :raises UserFriendlyError: 非 Windows 平台、exe 缺失、启动失败、
            进程提前退出、等待超时或输出中解析不到 display id 时。
        """
        with self._lock:
            if (
                self._display_id is not None
                and self._process is not None
                and self._process.poll() is None
            ):
                return self._display_id
            self._reset_state()
            return self._start(serial)

    def terminate(self) -> None:
        """显式终止外部 scrcpy 进程并清空缓存。

        当前任务流程不主动调用（窗口常驻、跨任务复用），仅保留显式停止能力。

        :return: 无返回值。
        """
        with self._lock:
            process = self._process
            self._reset_state()
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                logger.warning('Failed to terminate external scrcpy.', exc_info=True)

    def _reset_state(self) -> None:
        self._process = None
        self._display_id = None
        self._output_lines.clear()

    def _build_command(self, serial: str) -> list[str]:
        package = package_by_server(self._config.conf.game.server)
        return [
            self._exe_path,
            '-s',
            serial,
            f'--new-display={_VIRTUAL_DISPLAY_SIZE}',
            '--no-vd-system-decorations',
            f'--start-app={package}',
        ]

    def _start(self, serial: str) -> int:
        # 随包的是 Windows 可执行文件，非 Windows 平台不暴露该能力。
        if sys.platform != 'win32':
            raise UserFriendlyError('外部 scrcpy 虚拟屏仅支持 Windows。')
        if not os.path.isfile(self._exe_path):
            raise UserFriendlyError(f'未找到 scrcpy.exe：{self._exe_path}')

        command = self._build_command(serial)
        logger.info('Starting external scrcpy: %s', command)
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except OSError as exc:
            raise UserFriendlyError(f'启动 scrcpy.exe 失败：{exc}') from exc

        self._process = process
        ready = threading.Event()
        found: list[int | None] = [None]

        def _reader() -> None:
            assert process.stdout is not None
            try:
                for raw in iter(process.stdout.readline, b''):
                    line = raw.decode('utf-8', errors='replace').rstrip('\r\n')
                    # deque.append 在 CPython 下为原子操作，读线程独占写入即可。
                    self._output_lines.append(line)
                    logger.debug('[external scrcpy] %s', line)
                    match = _NEW_DISPLAY_RE.search(line)
                    if match is not None and found[0] is None:
                        found[0] = int(match.group(1))
                        ready.set()
                    # 解析到 id 后不能停止消费：输出无人读取会写满管道并反向阻塞 exe。
            except (OSError, ValueError):
                logger.warning('External scrcpy stdout reader stopped.', exc_info=True)
            finally:
                ready.set()

        threading.Thread(
            target=_reader, name='ExternalScrcpy-Reader', daemon=True
        ).start()

        if not ready.wait(timeout=self._timeout):
            self._fail('等待外部 scrcpy 虚拟屏超时', process)
        # 先判进程是否退出：server 启动失败时 stdout 直接结束、没有 id，
        # 此时报「提前退出」比「解析不到 id」更贴近真实原因。
        if process.poll() is not None:
            self._fail('外部 scrcpy 进程提前退出', process)
        display_id = found[0]
        if display_id is None:
            self._fail('未能从 scrcpy 输出中解析到虚拟屏 display id', process)
        self._display_id = display_id
        logger.info('External scrcpy virtual display ready: id=%s', display_id)
        return display_id

    def _fail(self, reason: str, process: subprocess.Popen) -> NoReturn:
        tail = '\n'.join(list(self._output_lines)[-_OUTPUT_TAIL_LINES:])
        self._reset_state()
        if process.poll() is None:
            try:
                process.terminate()
            except OSError:
                logger.warning(
                    'Failed to terminate external scrcpy after failure.', exc_info=True
                )
        message = reason
        if tail:
            message = f'{reason}\n\nscrcpy 输出：\n{tail}'
        raise UserFriendlyError(message)
