"""Background job runner: one job at a time, progress, cancel, log, summary.

Load, scan, export, rename and rebuild all run through :class:`JobRunner`.
The work function receives a :class:`JobContext` and reports through it;
the runner turns that into a :class:`JobResult` the UI can show.

UI-free: the caller passes ``spawn`` (e.g. Flet's ``page.run_thread``);
the default starts a daemon thread. Tests pass ``spawn=lambda fn: fn()``
to run synchronously.
"""
from __future__ import annotations

import threading
import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Optional


class JobCancelled(Exception):
    """Raised by :meth:`JobContext.check_cancel` after a cancel request."""


@dataclass
class JobResult:
    name: str
    status: str = 'running'  # 'ok' | 'cancelled' | 'failed'
    done: list = field(default_factory=list)      # [(item, message)]
    skipped: list = field(default_factory=list)   # [(item, reason)]
    failed: list = field(default_factory=list)    # [(item, reason)]
    warnings: list = field(default_factory=list)  # [(item, message)]: done, but worth checking
    error: str = ''
    log: list = field(default_factory=list)       # [(timestamp, message, is_error)]
    started: float = 0.0
    finished: float = 0.0

    @property
    def duration(self) -> float:
        return max(0.0, (self.finished or time.time()) - self.started)

    def summary(self) -> str:
        """One line, e.g. 'Export: 12 done, 1 skipped, 2 failed (3.4 s)'."""
        head = {'ok': '', 'cancelled': ' (cancelled)', 'failed': ' (failed)'}.get(self.status, '')
        parts = [f'{len(self.done)} done']
        if self.skipped:
            parts.append(f'{len(self.skipped)} skipped')
        if self.failed:
            parts.append(f'{len(self.failed)} failed')
        if self.warnings:
            parts.append(f'{len(self.warnings)} to check')
        line = f'{self.name}{head}: ' + ', '.join(parts) + f' ({self.duration:.1f} s)'
        if self.error:
            line += f'. Error: {self.error}'
        return line


class JobContext:
    """Handed to the work function; the only way it talks to the outside."""

    def __init__(self, result: JobResult, cancel_event: threading.Event,
                 on_log=None, on_progress=None):
        self._r = result
        self._cancel = cancel_event
        self._on_log = on_log
        self._on_progress = on_progress

    def log(self, msg: str, is_error: bool = False) -> None:
        self._r.log.append((time.time(), str(msg), bool(is_error)))
        if self._on_log is not None:
            try:
                self._on_log(str(msg), bool(is_error))
            except Exception:
                pass

    def progress(self, fraction: float, label: str = '') -> None:
        """Report progress as 0..1 (values outside are clamped)."""
        try:
            fraction = float(fraction)
        except (TypeError, ValueError):
            fraction = 0.0
        fraction = min(1.0, max(0.0, fraction))
        if self._on_progress is not None:
            try:
                self._on_progress(fraction, label)
            except Exception:
                pass

    def done(self, item, message: str = '') -> None:
        self._r.done.append((item, message))

    def skip(self, item, reason: str = '') -> None:
        self._r.skipped.append((item, reason))

    def fail(self, item, reason: str = '') -> None:
        self._r.failed.append((item, reason))

    def warn(self, item, message: str) -> None:
        """Something that worked but the user should check."""
        self._r.warnings.append((item, message))
        self.log(f'[CHECK] {item}: {message}', True)

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check_cancel(self) -> None:
        """Raise :class:`JobCancelled` if a cancel was requested."""
        if self._cancel.is_set():
            raise JobCancelled()


class JobRunner:
    """Runs one job at a time.

    Parameters
    ----------
    spawn : callable, optional
        ``spawn(fn)`` runs ``fn`` in the background. Default: daemon thread.
    on_log, on_progress : callable, optional
        Forwarded from every job's context.
    on_finish : callable, optional
        ``on_finish(result)`` after every job, whatever its outcome.
    """

    def __init__(self, spawn=None, on_log=None, on_progress=None, on_finish=None):
        self._spawn = spawn or self._thread
        self._on_log = on_log
        self._on_progress = on_progress
        self._on_finish = on_finish
        self._lock = threading.Lock()
        self._busy = False
        self._cancel = threading.Event()
        self.last_result: Optional[JobResult] = None

    @staticmethod
    def _thread(fn):
        threading.Thread(target=fn, daemon=True).start()

    @property
    def busy(self) -> bool:
        return self._busy

    def cancel(self) -> None:
        """Ask the running job to stop at its next check_cancel()."""
        self._cancel.set()

    def start(self, name: str, work: Callable[[JobContext], object]) -> bool:
        """Start ``work(ctx)``. Returns False (and does nothing) if busy."""
        with self._lock:
            if self._busy:
                return False
            self._busy = True
            self._cancel.clear()
        result = JobResult(name=name, started=time.time())
        ctx = JobContext(result, self._cancel, self._on_log, self._on_progress)

        def _run():
            try:
                work(ctx)
                result.status = 'cancelled' if self._cancel.is_set() else 'ok'
            except JobCancelled:
                result.status = 'cancelled'
                ctx.log('[STOP] Cancelled', True)
            except Exception as ex:
                result.status = 'failed'
                result.error = str(ex) or ex.__class__.__name__
                ctx.log('[FATAL] ' + result.error, True)
                ctx.log(traceback.format_exc().strip().splitlines()[-1], True)
            finally:
                result.finished = time.time()
                self.last_result = result
                with self._lock:
                    self._busy = False
                if self._on_finish is not None:
                    try:
                        self._on_finish(result)
                    except Exception:
                        pass

        self._spawn(_run)
        return True
