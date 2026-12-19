"""Check live providers without printing API keys or provider request URLs."""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
parser = argparse.ArgumentParser()
parser.add_argument('--ground', default='IIT Patna (Bihta)')
parser.add_argument('--env-file', type=Path, default=ROOT / '.env')
args = parser.parse_args()
if args.env_file.is_file():
    for line in args.env_file.read_text(encoding='utf-8-sig').splitlines():
        key, sep, value = line.partition('=')
        if sep and key.strip() in ('OPENAQ_API_KEY', 'OPENWEATHERMAP_API_KEY'):
            os.environ.setdefault(key.strip(), value.strip().strip(chr(34)).strip(chr(39)))

from core.grounds import GROUNDS
from core.live_provider import fetch_live
from core.live_advice import build_live_advice

ground = next((g for g in GROUNDS if g['name'] == args.ground), None)
if ground is None:
    parser.error('Choose a ground name from core/grounds.py.')
result = build_live_advice(fetch_live([ground], force=True))
g = result['grounds'][0]
print('Ground:', g['ground'])
print('Forecast:', g['status'], '| Window available:', bool(g.get('best_window')))
print('Station evidence:', g['station_evidence']['status'], '| Reports:', len(g['station_observations']))
for station in g['station_observations'][:3]:
    print(station['station'], '|', station['distance_km'], 'km |', station['observed_at'])
sys.exit(0 if g['status'] == 'estimated' else 2)
