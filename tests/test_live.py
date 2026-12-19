from core.live_advice import build_live_advice
from core.evaluation import metrics
def test_no_forecast_means_no_pick_and_no_data_decision():
    d={"grounds":[{"ground":"T","status":"estimated","model_pm25":120,"provider":"x","model_resolution_note":"g","forecast":[],"openaq_observations":[]}],"data_mode":"LIVE","providers":[],"disclaimer":""}
    r=build_live_advice(d); assert r["pick"] is None and r["decision"]=="NO_DATA"
def test_metrics_fail_closed():
    assert metrics()["status"] in ("insufficient_data","evaluated")

def test_aws_matching_rejects_far_station_and_old_forecast():
    from handlers.api import _match_pairs
    forecasts=[{"ground":"G","target_ts":2000,"issued_ts":1000,"predicted_pm25":40}]
    observations=[
      {"ground":"G","station_id":"near","observed_ts":2100,"distance_km":4,"pm25":50},
      {"ground":"G","station_id":"far","observed_ts":2100,"distance_km":40,"pm25":10},
      {"ground":"G","station_id":"future","observed_ts":900,"distance_km":2,"pm25":20}]
    m=_match_pairs(forecasts,observations)
    assert len(m)==1 and m[0][1]==50

def test_aws_matching_uses_unique_observation_once():
    from handlers.api import _match_pairs
    forecasts=[
      {"ground":"G","target_ts":2000,"issued_ts":1000,"predicted_pm25":40},
      {"ground":"G","target_ts":2010,"issued_ts":1010,"predicted_pm25":42}]
    observations=[{"ground":"G","station_id":"S1","observed_ts":2005,"distance_km":2,"pm25":50}]
    assert len(_match_pairs(forecasts,observations))==1

def test_history_and_forecast_split():
    now=1_800_000_000
    d={"grounds":[{"ground":"T","status":"estimated","model_pm25":42,"european_aqi_model":35,"provider":"x","model_resolution_note":"g",
       "forecast":[{"timestamp":now-7200,"pm25":55},{"timestamp":now,"pm25":42},{"timestamp":now+3600,"pm25":38}],
       "openaq_observations":[]}],"data_mode":"LIVE","providers":[],"disclaimer":""}
    r=build_live_advice(d,hours=1,now=now)
    g=r["grounds"][0]
    assert [p["pm25"] for p in g["history"]]==[55,42]
    assert [p["pm25"] for p in g["forecast"]]==[38]
    assert g["european_aqi_model"]==35
