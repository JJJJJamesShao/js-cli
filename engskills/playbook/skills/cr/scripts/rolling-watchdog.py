#!/usr/bin/env python3
"""Run an explicitly requested reviewer with rolling inactivity alerts, never a total deadline.
Command arguments after -- are passed directly, without a shell. This is not a scheduler.
"""
from __future__ import annotations
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def atomic_json(path, value):
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


class Progress:
    def __init__(self):
        self.pending = bytearray()
        self.events = 0
        self.seen = collections.deque(maxlen=256)
        self.seen_set = set()

    def consume(self, data):
        self.pending.extend(data)
        progressed = False
        while b'\n' in self.pending:
            line, _, remainder = self.pending.partition(b'\n')
            self.pending = bytearray(remainder)
            try:
                event = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if not isinstance(event, dict):
                continue
            role = event.get('role')
            if role not in ('assistant', 'tool'):
                continue  # Metadata / transport heartbeats are not completed review work.
            calls = event.get('tool_calls') or []
            content = event.get('content')
            if not calls and not content:
                continue
            # Ignore event IDs: identical repeated messages must not masquerade as progress.
            canonical = json.dumps({'role': role, 'calls': [c.get('function', c) for c in calls if isinstance(c, dict)], 'content': content}, sort_keys=True, ensure_ascii=False)
            digest = hashlib.sha256(canonical.encode()).hexdigest()
            if digest in self.seen_set:
                continue
            if len(self.seen) == self.seen.maxlen:
                self.seen_set.remove(self.seen[0])
            self.seen.append(digest)
            self.seen_set.add(digest)
            self.events += 1
            progressed = True
        # Bounded framing memory; raw output is always preserved on disk.
        if len(self.pending) > 8 * 1024 * 1024:
            self.pending = self.pending[-1024 * 1024:]
        return progressed


def run(args):
    out = Path(args.output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    names = ['stdout.jsonl', 'stderr.log', 'watchdog-events.jsonl', 'status.json', 'run.json']
    if any((out / name).exists() for name in names):
        raise ValueError('Use a new output directory; previous evidence will not be overwritten.')
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        raise ValueError('Supply the reviewer command after --.')
    if args.poll_seconds <= 0 or args.warn_after <= 0 or args.stall_after < args.warn_after:
        raise ValueError('Require poll > 0 and 0 < warn-after <= stall-after.')
    start = last_io = last_progress = time.monotonic()
    started = now()
    interrupted = []
    prior_handlers = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        prior_handlers[sig] = signal.signal(sig, lambda value, frame: interrupted.append(value))
    tracker = Progress()
    status = 'starting'
    process = None
    stopped_by_watchdog = False  # Alerts never terminate the reviewer.
    cancellation = False
    with (out / 'stdout.jsonl').open('wb') as stdout, (out / 'stderr.log').open('wb') as stderr, (out / 'watchdog-events.jsonl').open('w') as events:
        def emit(kind, **fields):
            events.write(json.dumps({'at': now(), 'event': kind, **fields}, ensure_ascii=False) + '\n')
            events.flush()
            print(json.dumps({'event': kind, **fields}, ensure_ascii=False), flush=True)
        def snapshot(state):
            at = time.monotonic()
            return {'state': state, 'startedAt': started, 'updatedAt': now(), 'pid': process.pid if process else None,
                    'elapsedSeconds': round(at - start, 2), 'idleIOSeconds': round(at - last_io, 2),
                    'idleProgressSeconds': round(at - last_progress, 2), 'progressEvents': tracker.events,
                    'warnAfterSeconds': args.warn_after, 'stallAfterSeconds': args.stall_after,
                    'hardTimeoutSeconds': None, 'watchdogTerminatedProcess': stopped_by_watchdog}
        try:
            process = subprocess.Popen(command, cwd=args.cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
            selector = selectors.DefaultSelector()
            for stream, dest in [(process.stdout, stdout), (process.stderr, stderr)]:
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, dest)
            emit('started', pid=process.pid, hardTimeoutSeconds=None)
            while selector.get_map() or process.poll() is None:
                if interrupted or (args.cancel_file and Path(args.cancel_file).exists()):
                    cancellation = True
                    emit('cancel_requested', source='signal' if interrupted else 'explicit_cancel_file')
                    # Only this owned session/group is affected. This is cancellation, not inactivity.
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
                    break
                for key, _ in selector.select(args.poll_seconds):
                    try:
                        data = os.read(key.fileobj.fileno(), 65536)
                    except BlockingIOError:
                        continue
                    if not data:
                        selector.unregister(key.fileobj)
                        key.fileobj.close()
                        continue
                    key.data.write(data)
                    key.data.flush()
                    last_io = time.monotonic()
                    if key.data is stdout and tracker.consume(data):
                        last_progress = time.monotonic()
                at = time.monotonic()
                idle = at - last_progress
                state = 'stalled_warning' if idle >= args.stall_after else 'idle_warning' if idle >= args.warn_after else 'running'
                if state != status:
                    emit(state, elapsedSeconds=round(at-start, 2), idleProgressSeconds=round(idle, 2), progressEvents=tracker.events)
                    status = state
                # Only scalar heartbeat metadata is published; never raw review contents.
                atomic_json(out / 'status.json', snapshot(status))
            returncode = process.wait()
            selector.close()
            final_state = 'cancelled' if cancellation else 'exited'
            result = snapshot(final_state)
            result.update(exitCode=returncode, finishedAt=now(), cancelled=cancellation,
                          timeoutOrigin=None, inactivityIsFailure=False,
                          completionMeaning='Process exit only; caller must separately validate final review JSON and full issue coverage.')
            atomic_json(out / 'status.json', result)
            atomic_json(out / 'run.json', result)
            emit(final_state, exitCode=returncode, elapsedSeconds=result['elapsedSeconds'])
            return returncode if returncode >= 0 else 128 - returncode
        except Exception as exc:
            # Do not silently kill a live reviewer because monitoring failed.
            result = snapshot('monitor_error')
            result.update(errorType=type(exc).__name__, processStillRunning=process is not None and process.poll() is None,
                          completionMeaning='Monitoring failed; inspect the recorded PID/session before any retry.')
            atomic_json(out / 'run.json', result)
            emit('monitor_error', errorType=type(exc).__name__, processStillRunning=result['processStillRunning'])
            return 1
        finally:
            for sig, handler in prior_handlers.items():
                signal.signal(sig, handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--cwd')
    parser.add_argument('--poll-seconds', type=float, default=5)
    parser.add_argument('--warn-after', type=float, default=180)
    parser.add_argument('--stall-after', type=float, default=600)
    parser.add_argument('--cancel-file', help='Optional per-run explicit stop marker; never created automatically.')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        return run(args)
    except ValueError as exc:
        parser.error(str(exc))

if __name__ == '__main__':
    sys.exit(main())
