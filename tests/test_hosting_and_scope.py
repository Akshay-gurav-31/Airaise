import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from core import data
from handlers import api

ROOT = Path(__file__).resolve().parents[1]


def test_saved_scope_only_fetches_custom_locations(monkeypatch):
    selected = [{'name': 'Campus A', 'lat': 25, 'lon': 85, 'custom': True}]
    calls = []
    def fetch(grounds, force=False):
        calls.extend(grounds)
        return {'grounds': [], 'observations': [], 'errors': [], 'data_mode': 'LIVE', 'providers': [], 'disclaimer': ''}
    monkeypatch.setattr(data, 'fetch_with_snapshots', fetch)
    monkeypatch.setattr(data, 'record_forecasts', lambda x: None)
    monkeypatch.setattr(data, 'record_observations', lambda x: None)
    monkeypatch.setattr(data, 'metrics', lambda: {})
    monkeypatch.delenv('TABLE', raising=False)
    data.get_snapshot(custom_locations=selected, scope='saved')
    assert calls == selected
    with pytest.raises(ValueError):
        data.get_snapshot(scope='unknown')


def test_hosted_api_routes_and_scope(monkeypatch):
    monkeypatch.delenv('TABLE', raising=False)
    monkeypatch.setattr(api, 'get_snapshot', lambda *args: {'scope': args[-1]})
    result = api.handler({'rawPath': '/advice', 'queryStringParameters': {'scope': 'saved'}}, None)
    assert result['statusCode'] == 200 and json.loads(result['body'])['scope'] == 'saved'
    assert api.handler({'rawPath': '/health'}, None)['statusCode'] == 200
    assert api.handler({'rawPath': '/advice', 'queryStringParameters': {'hours': 'bad'}}, None)['statusCode'] == 400


def test_same_physical_report_is_counted_once_across_grounds():
    forecasts = [{'ground': g, 'target_ts': 2000, 'issued_ts': 1000, 'predicted_pm25': 40} for g in ('A', 'B')]
    observations = [{'ground': g, 'station_id': 'S', 'observed_ts': 2000, 'distance_km': 2, 'pm25': 45} for g in ('A', 'B')]
    assert len(api._match_pairs(forecasts, observations)) == 1


def test_frontend_build_requires_api_and_outputs_only_public_assets(tmp_path):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is required for the Amplify build')
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'web').mkdir()
    shutil.copy2(ROOT / 'scripts/build-frontend.mjs', tmp_path / 'scripts/build-frontend.mjs')
    assets = ('index.html', 'sky-background.mp4', 'sky-poster.jpg', 'logo-mark.png', 'favicon.ico', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png')
    for name in (*assets, 'private.txt'):
        (tmp_path / 'web' / name).write_text('test', encoding='utf-8')
    env = os.environ.copy()
    env.pop('CAW_API_BASE', None)
    command = [node, str(tmp_path / 'scripts/build-frontend.mjs')]
    assert subprocess.run(command, env=env, capture_output=True).returncode != 0
    env['CAW_API_BASE'] = 'https://example.com/advice'
    subprocess.run(command, env=env, check=True, capture_output=True)
    output = tmp_path / 'amplify-dist'
    assert {p.name for p in output.iterdir()} == {*assets, 'config.js'}
    assert 'https://example.com/advice' in (output / 'config.js').read_text(encoding='utf-8')
