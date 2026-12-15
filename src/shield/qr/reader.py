"""Bounded subprocess: three-second deadline, RSS watchdog, no temporary files."""
import concurrent.futures
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

MAX_BYTES = 8 * 1024 * 1024
DEADLINE = 3.0
MAX_RSS_KIB = 768 * 1024
_SLOTS = threading.BoundedSemaphore(2)
ERRORS = {
    'size': 'Use an image no larger than 8 MiB.',
    'type': 'Use a PNG, JPEG or WEBP image.',
    'pixels': 'Use an image no larger than 12 megapixels.',
    'animated': 'Use a still image, rather than an animated image.',
    'unavailable': 'QR decoding is not available on this computer.',
    'unreadable': 'The image could not be read.',
    'timeout': 'The image took too long to decode.',
    'memory': 'The image exceeded the decoder memory limit.',
    'busy': 'The QR checker is busy. Please try again.',
}


class _TaskInfo(ctypes.Structure):   # macOS struct proc_taskinfo (96 bytes); only resident_size is read
    _fields_ = [('virtual_size', ctypes.c_uint64), ('resident_size', ctypes.c_uint64), ('total_user', ctypes.c_uint64),
                ('total_system', ctypes.c_uint64), ('threads_user', ctypes.c_uint64), ('threads_system', ctypes.c_uint64)] + \
               [(f'i{n}', ctypes.c_int32) for n in range(12)]


def _rss_kib(pid):
    """Resident memory of the decoder in KiB, or None when it cannot be read.

    Read in-process, never by starting /bin/ps: a sandboxed run (tests/golden/run.py uses sandbox-exec) is refused that
    executable, and the check must keep working there. None is treated by the caller as "cannot verify", which stops the decode.
    """
    try:
        if sys.platform == 'darwin':
            info = _TaskInfo()
            libc = ctypes.CDLL('/usr/lib/libSystem.B.dylib')
            libc.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
            libc.proc_pidinfo.restype = ctypes.c_int
            if libc.proc_pidinfo(pid, 4, 0, ctypes.byref(info), ctypes.sizeof(info)) != ctypes.sizeof(info):   # 4 = PROC_PIDTASKINFO
                return None
            return info.resident_size // 1024
        with open(f'/proc/{pid}/statm', 'rb') as handle:
            return int(handle.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') // 1024
    except (OSError, ValueError, IndexError, AttributeError):
        return None


class QrError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(ERRORS.get(code, ERRORS['unreadable']))


def read_qr(data):
    if not data or len(data) > MAX_BYTES:
        raise QrError('size')
    if sys.platform not in ('darwin', 'linux'):
        raise QrError('unavailable')
    if not _SLOTS.acquire(blocking=False):
        raise QrError('busy')
    process = None
    try:
        start = time.monotonic()
        process = subprocess.Popen([sys.executable, '-I', '-B', str(Path(__file__).with_name('worker.py'))],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(process.communicate, data)
            try:
                while not future.done():
                    if time.monotonic() - start >= DEADLINE:
                        raise QrError('timeout')
                    rss = _rss_kib(process.pid)
                    if rss is None:
                        # Either the decoder just exited (reaped by the thread that waits on it) or its memory cannot be read.
                        # Give that thread a moment to finish; only a decoder still running and unreadable stops the decode.
                        time.sleep(0.05)
                        if not future.done() and process.poll() is None:
                            raise QrError('unavailable')
                        continue
                    if rss > MAX_RSS_KIB:
                        raise QrError('memory')
                    time.sleep(0.02)
            finally:
                if process.poll() is None:
                    process.kill()
            output, _ = future.result()
        if time.monotonic() - start > DEADLINE:
            raise QrError('timeout')
        if process.returncode or len(output) > 400_000:
            raise QrError('unreadable')
        result = json.loads(output)
        if 'error' in result:
            raise QrError(result['error'])
        return result
    except QrError:
        raise
    except Exception:
        raise QrError('unreadable') from None
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
        _SLOTS.release()
