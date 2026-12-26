"""Container PID 1. Gunicorn and each recyclable lane are direct children."""
import os
import signal
import sys
import time


def supervise(count, gunicorn):
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    web_env = dict(os.environ, FASHIONISTA_PRELOAD='1',
                   FIGHT_CACHE_DIR=os.environ.get('FIGHT_CACHE_DIR') or '/tmp/fashionista-fights')
    web = os.posix_spawnp(gunicorn[0], gunicorn, web_env)
    lanes = {}
    pending = dict.fromkeys(range(count), 0)
    deadline = None
    result = 0

    while web or lanes:
        pid, status = os.waitpid(-1, os.WNOHANG)
        if pid:
            if pid == web:
                result = os.waitstatus_to_exitcode(status)
                web = None
                stopping = True
            elif pid in lanes:
                lane = lanes.pop(pid)
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if not stopping:
                    print('Search lane %d exited (%d), restarting in 5s' %
                          (lane, os.waitstatus_to_exitcode(status)))
                    pending[lane] = time.monotonic() + 5
            continue

        now = time.monotonic()
        if stopping:
            if deadline is None:
                deadline = now + 110
                for child in ([web] if web else []) + list(lanes):
                    os.kill(child, signal.SIGTERM)
            elif now >= deadline:
                print('Shutdown timed out', file=sys.stderr)
                return 1
        else:
            for lane, due in list(pending.items()):
                if stopping or now < due:
                    continue
                args = [sys.executable, 'manage.py', 'long_search_worker', '--lane', str(lane)]
                try:
                    child = os.posix_spawn(sys.executable, args, os.environ, setpgroup=0)
                except OSError as error:
                    print('Cannot start search lane %d: %s' % (lane, error), file=sys.stderr)
                    pending[lane] = now + 5
                else:
                    lanes[child] = lane
                    del pending[lane]
        time.sleep(0.25)
    return result


if __name__ == '__main__':
    sys.exit(supervise(int(sys.argv[1]), sys.argv[2:]))
