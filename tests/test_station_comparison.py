from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from core.live_advice import build_live_advice
from core.station_evidence import normalize_pm25, station_evidence
from core import live_provider, snapshots

NOW = 1_800_000_000
TZ = ZoneInfo('Asia/Kolkata')


def reading(name, km, age, value=42):
    return {'name': name, 'station_id': name, 'distance_km': km,
            'pm25': value, 'ts': NOW - age * 3600, 'source': 'OpenAQ measured'}


def test_near_far_stale_and_timestamp_are_distinct():
    rows, evidence = station_evidence([reading('old', 1, 8), reading('far', 12, 1),
        reading('near', 2, .5)], NOW, TZ)
    assert evidence['status'] == 'nearby_fresh'
    assert [r['evidence_status'] for r in rows] == ['nearby_fresh', 'distant_fresh', 'stale']
    assert datetime.fromisoformat(rows[0]['observed_at']).timestamp() == NOW - 1800
    assert station_evidence([reading('far', 12, 1)], NOW, TZ)[1]['status'] == 'distant_fresh'
    assert station_evidence([reading('old', 1, 8)], NOW, TZ)[1]['status'] == 'stale_only'


def test_invalid_or_missing_evidence_is_never_nearby():
    rows, evidence = station_evidence([reading('future', 1, -2), reading('outside', 26, 1),
        reading('missing', None, 1), reading('invalid', 1, 1, float('nan'))], NOW, TZ, 'not_configured')
    assert rows == [] and evidence['status'] == 'not_configured'
    assert station_evidence([], NOW, TZ, 'unavailable')[1]['status'] == 'unavailable'


def test_units_are_converted_or_excluded():
    assert normalize_pm25(.04, 'mg/m³') == 40
    assert normalize_pm25(42000, 'ng/m³') == 42
    assert normalize_pm25(42, 'µg/m³') == 42
    assert normalize_pm25(42, 'ppm') is None
    assert normalize_pm25(float('inf'), 'ug/m3') is None


def test_station_data_survives_missing_forecast():
    payload = {'grounds': [{'ground': 'A', 'status': 'no_data', 'forecast': [],
        'openaq_observations': [reading('near', 2, .5)], 'station_status': 'ok'}],
        'data_mode': 'LIVE', 'providers': [], 'disclaimer': ''}
    result = build_live_advice(payload, now=NOW)
    assert result['pick'] is None
    assert result['grounds'][0]['station_evidence']['status'] == 'nearby_fresh'
    assert result['grounds'][0]['station_observations'][0]['station'] == 'near'


def test_openaq_latest_uses_sensor_units_and_report_time(monkeypatch):
    stamp = datetime.fromtimestamp(NOW, timezone.utc).isoformat()
    def get(url, headers=None, timeout=None):
        if '/latest' in url:
            return {'results': [{'sensorsId': 7, 'value': .042, 'datetime': {'utc': stamp},
                                  'coordinates': {'latitude': 25.6, 'longitude': 85.1}}]}
        return {'results': [{'id': 3, 'name': 'Campus monitor',
            'coordinates': {'latitude': 25.6, 'longitude': 85.1},
            'sensors': [{'id': 7, 'parameter': {'name': 'pm25', 'units': 'mg/m³'}}]}]}
    monkeypatch.setattr(live_provider, '_get', get)
    monkeypatch.setattr(live_provider.time, 'time', lambda: NOW)
    data = live_provider._openaq_near({'name': 'A', 'lat': 25.6, 'lon': 85.1}, 'test')
    assert data['status'] == 'ok'
    assert data['observations'][0]['pm25'] == 42
    assert data['observations'][0]['ts'] == NOW


def test_snapshot_age_and_custom_locations_fall_back(monkeypatch):
    class Table:
        def get_item(self, Key):
            return {'Item': {'fetched_at': Decimal(NOW - 100), 'ground_data': {
                'ground': 'A', 'status': 'estimated', 'lat': Decimal('25'), 'lon': Decimal('85')}}}
    calls = []
    def live(grounds, force=False):
        calls.extend(g['name'] for g in grounds)
        return {'grounds': [{'ground': g['name'], 'openaq_observations': []} for g in grounds],
                'observations': [], 'errors': [], 'providers': []}
    monkeypatch.setattr(snapshots, 'fetch_live', live)
    grounds = [{'name': 'A', 'lat': 25, 'lon': 85}, {'name': 'B', 'lat': 25, 'lon': 85, 'custom': True}]
    result = snapshots.fetch_with_snapshots(grounds, table=Table(), now=NOW)
    assert [g['ground'] for g in result['grounds']] == ['A', 'B'] and calls == ['B']
    calls.clear()
    snapshots.fetch_with_snapshots(grounds[:1], table=Table(), now=NOW + 6000)
    assert calls == ['A']
