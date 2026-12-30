"""Independent maintenance, autonomous reading and semantic jobs. No outbound transport."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import importlib.util
import json
from pathlib import Path
import sys
import time

from . import profile, state
from .runtime import Runtime


class Worker:
    def __init__(self, root, *, generate=None, read=None, summarize=None):
        self.root = Path(root)
        self.generate, self.read, self.summarize = generate, read, summarize
        self.last_summary = self.reviewed_on = None

    def __enter__(self):
        self.lease = profile.claim(self.root, 'worker')
        try:
            self.runtime = Runtime(self.root, profile.load(self.root))
            self.runtime.life.generate = self.generate
            self.runtime.life.read_tool = self.read
            if self.summarize:
                self.runtime.memory_archive.connect(self.summarize)
            return self
        except BaseException:
            self.lease.close()
            raise

    def __exit__(self, *exc):
        self.lease.close()

    def step(self):
        if self.lease.closed:
            raise RuntimeError('worker_closed')
        r = self.runtime
        result = {}
        # Isolate failures. An unavailable reader must not prevent maintenance.
        def run(name, action):
            try:
                result[name] = action()
            except Exception as exc:
                result[name] = {'error': type(exc).__name__}

        def maintain():
            # Lazy PAD decay already runs on every turn. Reviews are idempotent by date.
            today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
            if today == self.reviewed_on:
                return 'already_reviewed'
            reviews = state.daily_reflect_all(self.root, owner_filter=r.owner)
            if not reviews:
                raise ValueError('missing_private_state')
            self.reviewed_on = today
            return reviews[0]['status']

        def activity():
            if not self.generate:
                return 'not_connected'
            if r.life.config()['tools'] and not self.read:
                return 'reader_unavailable'
            return r.life.run_once()

        def summaries():
            if not self.summarize:
                return 'not_connected'
            if self.last_summary is not None and time.monotonic() - self.last_summary < r.memory_archive.config()['interval_seconds']:
                return 'waiting'
            self.last_summary = time.monotonic()
            return r.memory_archive.run_once(r.owner)['status']

        run('reflection', maintain)
        run('life', activity)
        run('memory', summaries)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--driver', type=Path, help='Trusted local Python driver. Never selected by a model.')
    parser.add_argument('--life', action='store_true')
    parser.add_argument('--summaries', action='store_true')
    parser.add_argument('--loop', action='store_true')
    args = parser.parse_args()
    if (args.life or args.summaries) and not args.driver:
        parser.error('Specify a trusted driver for background calls')
    options = {}
    if args.driver and (args.life or args.summaries):
        spec = importlib.util.spec_from_file_location('local_driver', args.driver.resolve(strict=True))
        driver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(driver)
        if not callable(getattr(driver, 'generate', None)):
            parser.error('Driver must define generate(messages, **options)')
        if args.life:
            options.update(generate=driver.generate, read=getattr(driver, 'read', None))
        if args.summaries:
            options['summarize'] = driver.generate
    with Worker(args.root, **options) as worker:
        while True:
            result = worker.step()
            print(json.dumps(result), flush=True)
            if not args.loop:
                return int(any(isinstance(v, dict) and 'error' in v for v in result.values()))
            time.sleep(30)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit('Worker stopped: ' + type(exc).__name__)
