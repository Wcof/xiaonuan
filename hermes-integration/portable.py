"""Platform paths and bounded advisory locks; no services or global configuration."""
import errno
import os
from pathlib import Path
import stat
import time


def default_home(environ=None, platform=None):
    environ = os.environ if environ is None else environ
    platform = os.name if platform is None else platform
    if environ.get('HERMES_HOME'):
        return Path(environ['HERMES_HOME']).expanduser()
    if platform == 'nt':
        return Path(environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'hermes'
    return Path.home() / '.hermes'


def acquire_lock(path, *, blocking=True, timeout=30):
    """Return a locked file; closing releases it. Never unlink a live lock inode.

    Windows locks byte zero with msvcrt; POSIX uses flock. Nonblocking claims
    return None on contention; blocking transactions have a finite deadline.
    """
    path = Path(path)
    if path.is_symlink():
        raise ValueError('symlink_lock')
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    stream = os.fdopen(fd, 'r+b', buffering=0)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('invalid_lock_file')
        if os.name != 'nt':
            os.chmod(path, 0o600)
        if os.fstat(fd).st_size == 0:
            stream.write(b'\0')
        deadline = time.monotonic() + timeout
        while True:
            try:
                stream.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return stream
            except OSError as exc:
                if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                if not blocking:
                    stream.close()
                    return None
                if time.monotonic() >= deadline:
                    raise TimeoutError('state_lock_timeout') from None
                time.sleep(.02)
    except BaseException:
        stream.close()
        raise
