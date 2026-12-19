import importlib
import time
from types import SimpleNamespace

import boto3
from handlers import api


def test_ingest_writes_snapshot_and_excludes_unknown_distance(monkeypatch):
    items = []
    table = SimpleNamespace(put_item=lambda Item: items.append(Item))
    monkeypatch.setenv('TABLE', 'test-table')
    monkeypatch.setattr(boto3, 'resource', lambda name: SimpleNamespace(Table=lambda name: table))
    ingest = importlib.import_module('handlers.ingest')
    monkeypatch.setattr(ingest, 'TABLE', table)
    now = int(time.time())
    ground = {'ground': 'A', 'status': 'estimated', 'fetched_at': now,
              'forecast': [{'timestamp': now + 3600, 'pm25': 42}]}
    live = {'grounds': [ground], 'observations': [
        {'ground': 'A', 'station_id': 'S', 'ts': now, 'pm25': 40, 'distance_km': 2},
        {'ground': 'A', 'station_id': 'unknown', 'ts': now, 'pm25': 40}], 'errors': []}
    monkeypatch.setattr(ingest, 'fetch_live', lambda grounds: live)
    monkeypatch.setattr(api, 'dynamo_metrics', lambda table, now: {'status': 'insufficient_data', 'matched_pairs': 0})
    result = ingest.handler({}, None)
    assert result['stored_forecast_points'] == 1
    assert result['stored_station_observations'] == 1
    assert {item['pk'] for item in items} == {'SNAPSHOT#A', 'FORECAST#A', 'OBS#A', 'METRICS#GLOBAL'}
