"""进度展示状态：把 app 进度事件映射为 Qt 可展示的引用。"""

from __future__ import annotations

from dataclasses import dataclass, field

from kotonebot.app.progress import ErrorRef, MessageRef, TaskProgressEvent

StatusT = list[MessageRef] | MessageRef


def _empty_text() -> MessageRef:
    """空文本引用。"""
    return MessageRef('literal', {'text': ''})


@dataclass(slots=True)
class ProgressState:
    """进度面板的可展示状态。"""

    status_text: StatusT = field(default_factory=lambda: MessageRef('status.ready'))
    progress_percent: int = 0
    last_error_text: MessageRef | ErrorRef = field(default_factory=_empty_text)
    stop_requested: bool = False
    stopped: bool = False


def _to_int(value: object) -> int | None:
    """安全转换整数。"""
    try:
        return int(value)  # type: ignore[arg-type]
    except Exception:
        return None


def _phase_parts(event: TaskProgressEvent) -> list[MessageRef]:
    """把分组路径转为可展示的引用。"""
    parts: list[MessageRef] = []
    for ref in event.phase_path:
        if ref.total is not None:
            parts.append(MessageRef('progress.phase_with_count', {
                'name': ref.name,
                'current': ref.current,
                'total': ref.total,
            }))
        else:
            parts.append(ref.name)
    return parts


def progress_event_to_state(event: TaskProgressEvent, prev: ProgressState | None = None) -> ProgressState:
    """按事件更新展示状态。"""
    state = ProgressState(
        status_text=(prev.status_text if prev else MessageRef('status.ready')),
        progress_percent=(prev.progress_percent if prev else 0),
        last_error_text=(prev.last_error_text if prev else _empty_text()),
        stop_requested=(prev.stop_requested if prev else False),
        stopped=(prev.stopped if prev else False),
    )

    percent = event.percent
    current = event.phase_path[-1].current if event.phase_path else None
    total = event.phase_path[-1].total if event.phase_path else None
    if percent is None and current is not None and total is not None and total > 0:
        percent = int(current * 100 / total)

    if event.run_total_tasks is not None and event.run_total_tasks > 0 \
            and event.run_completed_tasks is not None:
        completed = max(0, min(event.run_total_tasks, event.run_completed_tasks))
        task_progress = max(0, min(100, percent or 0))
        percent = int(((completed + (task_progress / 100.0)) / event.run_total_tasks) * 100)

    if percent is None:
        if event.kind == 'started':
            percent = 0
        elif event.kind == 'finished':
            percent = 100
    if percent is not None:
        state.progress_percent = max(0, min(100, percent))

    task_ref = MessageRef(f'task.{event.task_id}')

    if event.kind == 'failed':
        error_text = event.error or ErrorRef('progress.unknown_error')
        if error_text.key == 'error.literal' \
                and str(error_text.params.get('text', '')).lower() == 'keyboardinterrupt':
            state.stopped = True
            state.last_error_text = _empty_text()
            state.status_text = MessageRef('status.stopped')
            return state
        error_ref = ErrorRef('progress.task_error', {'task': task_ref, 'error': error_text})
        state.last_error_text = error_ref
        state.stopped = False
        state.status_text = error_ref
        return state

    if event.kind == 'started':
        state.last_error_text = _empty_text()
        state.stopped = False

    parts: list[MessageRef] = [task_ref, *_phase_parts(event)]
    if event.message is not None:
        parts.append(event.message)
    state.status_text = parts
    return state
