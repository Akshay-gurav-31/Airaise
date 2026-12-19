"""Read recent scheduled ground snapshots, falling back to live providers."""
import logging
import os
import time
from decimal import Decimal

from .live_provider import fetch_live

MAX_SNAPSHOT_AGE_SECONDS = 90 * 60
log = logging.getLogger('caw')


def _native(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_native(x) for x in value]
    if isinstance(value, dict):
        return {k: _native(v) for k, v in value.items()}
    return value


def fetch_with_snapshots(grounds, force=False, table=None, now=None):
    if force or not os.getenv('TABLE') and table is None:
        return fetch_live(grounds, force=force)
    now = time.time() if now is None else now
    cached = {}
    try:
        if table is None:
            import boto3
            table = boto3.resource('dynamodb').Table(os.environ['TABLE'])
        for ground in grounds:
            if ground.get('custom'):
                continue
            item = table.get_item(Key={'pk': 'SNAPSHOT#' + ground['name'], 'sk': 'LATEST'}).get('Item')
            if not item:
                continue
            age = now - float(item.get('fetched_at', 0))
            data = _native(item.get('ground_data') or {})
            if (0 <= age <= MAX_SNAPSHOT_AGE_SECONDS and data.get('status') == 'estimated'
                    and abs(float(data.get('lat', 999)) - ground['lat']) < .0001
                    and abs(float(data.get('lon', 999)) - ground['lon']) < .0001):
                data['fetched_at'] = float(item['fetched_at'])
                cached[ground['name']] = data
    except Exception:
        log.warning('Scheduled snapshots unavailable; using live providers', exc_info=True)
        cached = {}
    missing = [g for g in grounds if g['name'] not in cached]
    live = fetch_live(missing) if missing else fetch_live([])
    by_name = {g['ground']: g for g in live['grounds']}
    by_name.update(cached)
    ordered = [by_name[g['name']] for g in grounds if g['name'] in by_name]
    return {**live, 'grounds': ordered,
            'observations': [o for g in ordered for o in g.get('openaq_observations', [])]}
