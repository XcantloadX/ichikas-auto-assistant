from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Property, Signal

from kotonebot.app.progress import ErrorRef, MessageRef

from iaa.context import hub as progress_hub
from iaa.i18n import normalize_language
from iaa.progress import ProgressHub, TaskProgressEvent, resolve_ref

from ..models import ProgressState, progress_event_to_state


class ProgressBridge(QObject):
    changed = Signal()

    def __init__(
        self,
        get_language: Callable[[], str],
        parent: QObject | None = None,
        hub: ProgressHub | None = None,
    ) -> None:
        super().__init__(parent)
        self._get_language = get_language
        self._state = ProgressState()
        _hub = hub if hub is not None else progress_hub()
        self._unsubscribe = _hub.subscribe(self._on_event)

    def close(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    def _on_event(self, event: TaskProgressEvent) -> None:
        self._state = progress_event_to_state(event, self._state)
        self.changed.emit()

    def on_language_changed(self) -> None:
        self.changed.emit()

    def _resolve(self, value: 'list[MessageRef] | MessageRef | ErrorRef | str') -> str:
        lang = normalize_language(self._get_language())
        if isinstance(value, list):
            return ' > '.join(
                rendered for ref in value
                if (rendered := resolve_ref(ref, lang))
            )
        return resolve_ref(value, lang)

    def _get_status_text(self) -> str:
        return self._resolve(self._state.status_text)

    def _get_progress_percent(self) -> int:
        return self._state.progress_percent

    def _get_last_error_text(self) -> str:
        return self._resolve(self._state.last_error_text)

    statusText = Property(str, _get_status_text, notify=changed)
    progressPercent = Property(int, _get_progress_percent, notify=changed)
    lastErrorText = Property(str, _get_last_error_text, notify=changed)
