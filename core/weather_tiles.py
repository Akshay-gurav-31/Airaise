"""Shared OpenWeather map-layer delivery for local and hosted views."""
import os
import re
import urllib.error
import urllib.request

TILE = re.compile(r'(?:^|/)ow-tile/(temp_new|wind_new|clouds_new|precipitation_new)/([0-9]{1,2})/([0-9]+)/([0-9]+)\.png$')


def weather_tile(path):
    match = TILE.search(path)
    if not match:
        return 404, b'Tile not found', 'text/plain'
    layer, z, x, y = match.groups()
    z, x, y = int(z), int(x), int(y)
    if z > 18 or x >= (1 << z) or y >= (1 << z):
        return 400, b'Invalid tile coordinates', 'text/plain'
    key = os.getenv('OPENWEATHERMAP_API_KEY', '').strip()
    if not key:
        return 404, b'OpenWeather is not configured', 'text/plain'
    url = f'https://tile.openweathermap.org/map/{layer}/{z}/{x}/{y}.png?appid={key}'
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'ClearAirWindow/2.1'})
        with urllib.request.urlopen(request, timeout=8) as response:
            return 200, response.read(), 'image/png'
    except urllib.error.HTTPError as error:
        return (502 if error.code >= 500 else error.code), b'Weather tile unavailable', 'text/plain'
    except Exception:
        return 504, b'Weather tile timeout', 'text/plain'


def provider_status():
    return {'status': 'ok', 'ow_tiles': bool(os.getenv('OPENWEATHERMAP_API_KEY', '').strip()),
            'openaq': bool(os.getenv('OPENAQ_API_KEY', '').strip())}
