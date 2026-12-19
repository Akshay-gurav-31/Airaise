"""Summarize measured station evidence without changing model forecasts."""
import math
from datetime import datetime

FRESH_HOURS = 3.0
NEAR_KM = 5.0
MAX_KM = 25.0


def normalize_pm25(value, unit):
    """Return PM2.5 in micrograms per cubic metre, or None for unknown units."""
    key = str(unit or '').lower().replace('µ', 'u').replace('μ', 'u')
    key = key.replace('³', '3').replace('^', '').replace(' ', '')
    factor = {'ug/m3': 1, 'mg/m3': 1000, 'ng/m3': .001}.get(key)
    try:
        v = float(value) * factor if factor is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    return v if v is not None and math.isfinite(v) and 0 <= v <= 2000 else None


def station_evidence(observations, now, tz, provider_status='no_stations'):
    """Keep old readings visible and describe their relevance to each ground."""
    rows = []
    for o in observations:
        try:
            distance, value, timestamp = float(o['distance_km']), float(o['pm25']), float(o['ts'])
            if not all(math.isfinite(v) for v in (distance, value, timestamp)):
                continue
            if not (0 <= distance <= MAX_KM and 0 <= value <= 2000 and 0 < timestamp <= now + 300):
                continue
            age = max(0, (now - timestamp) / 3600)
            stale = age > FRESH_HOURS
            proximity = 'nearby' if distance <= NEAR_KM else 'distant'
            rows.append({
                'station': o.get('name') or 'Station', 'station_id': o.get('station_id'),
                'location_id': o.get('location_id'), 'distance_km': round(distance, 2),
                'parameter': 'PM2.5', 'unit': 'µg/m³', 'value': round(value, 1),
                'observed_at': datetime.fromtimestamp(timestamp, tz).isoformat(),
                'age_hours': round(age, 2), 'stale': stale, 'proximity': proximity,
                'evidence_status': 'stale' if stale else proximity + '_fresh',
                'source': o.get('source') or 'OpenAQ measured',
            })
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
    rows.sort(key=lambda r: (r['stale'], r['distance_km'], r['age_hours']))
    if any(r['evidence_status'] == 'nearby_fresh' for r in rows):
        status, note = 'nearby_fresh', 'A recent monitor is within 5 km. Local conditions may still differ.'
    elif any(not r['stale'] for r in rows):
        status, note = 'distant_fresh', 'Recent measurements are more than 5 km away and may not represent this ground.'
    elif rows:
        status, note = 'stale_only', 'Available measurements are over 3 hours old. Current ground conditions are uncertain.'
    elif provider_status == 'not_configured':
        status, note = 'not_configured', 'Station data is not configured. This is a model-only comparison.'
    elif provider_status in ('unavailable', 'partial'):
        status, note = 'unavailable', 'The station provider could not be reached. Try refreshing.'
    else:
        status, note = 'no_stations', 'No usable PM2.5 station readings were returned within 25 km.'
    if provider_status == 'partial' and rows:
        note += ' Some station lookups were incomplete.'
    return rows, {'status': status, 'note': note, 'station_count': len(rows),
                  'provider_status': provider_status, 'near_km': NEAR_KM,
                  'fresh_hours': FRESH_HOURS, 'max_km': MAX_KM}
