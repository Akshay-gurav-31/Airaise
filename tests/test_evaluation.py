import os
from datetime import datetime, timezone

def test_local_evaluation_requires_unique_station_observation(tmp_path, monkeypatch):
    monkeypatch.setenv('CAW_EVAL_DB', str(tmp_path / 'eval.sqlite3'))
    from core.evaluation import record_forecasts, record_observations, metrics
    now = 1_800_000_000
    record_forecasts([{'ground':'Ground A','forecast':[
        {'timestamp':now+3600,'pm25':40}, {'timestamp':now+3610,'pm25':42}]}], now=now)
    record_observations([
        {'ground':'Ground A','station_id':'sensor-1','name':'Station 1','distance_km':3,'ts':now+3650,'pm25':50},
        {'ground':'Ground A','station_id':'sensor-2','name':'Station 2','ts':now+3650,'pm25':55}, # unknown distance: excluded
    ])
    result=metrics()
    assert result['status']=='insufficient_data'
    assert result['matched_pairs']==1
    assert result['stations']==1
