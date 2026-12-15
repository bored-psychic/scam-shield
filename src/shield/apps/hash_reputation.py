"""Opt-in hash reports only. Never upload a file, URL, metadata or sample."""
from collections import deque
import hashlib
import json
import os
import threading
import time

from shield.core import net

_lock = threading.Lock()
_minute = deque()
_daily = deque()
UNAVAILABLE = 'Reputation lookup not available'


def lookup(data):
    key = os.environ.get('SHIELD_HASH_API_KEY', '')
    if (os.environ.get('SHIELD_HASH_LOOKUP_ENABLED') != '1'
            or os.environ.get('SHIELD_HASH_LIVE_APPROVED') != '1' or not key):
        return 'unavailable', False
    now = time.monotonic()
    with _lock:
        while _minute and now - _minute[0] >= 60: _minute.popleft()
        while _daily and now - _daily[0] >= 86400: _daily.popleft()
        if len(_minute) >= 4 or len(_daily) >= 500:
            return 'unavailable', False
        _minute.append(now); _daily.append(now)
    digest = hashlib.sha256(data).hexdigest()
    try:
        response = net.request('https://www.virustotal.com/api/v3/files/' + digest,
            kind='apk_hash', headers={'x-apikey': key, 'Accept': 'application/json'}, max_bytes=256_000)
        if response.status == 404:
            return 'not_found', True
        if response.status != 200:
            return 'unavailable', True
        result = json.loads(response.body)
        item = result['data']
        stats = item['attributes']['last_analysis_stats']
        if (item.get('id') != digest or item.get('type') != 'file' or not isinstance(stats, dict)
                or not stats or any(type(value) is not int or not 0 <= value <= 10000 for value in stats.values())
                or 'malicious' not in stats):
            return 'unavailable', True
        return ('malicious' if stats['malicious'] > 0 else 'no_warning'), True
    except MemoryError:
        raise   # Lv4b M2: the worker's memory exit, as in apk.analyse_apk
    except Exception:
        return 'unavailable', True
