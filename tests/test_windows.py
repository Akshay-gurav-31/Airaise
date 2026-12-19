import time,os,tempfile
from datetime import datetime,timedelta
from core.windows import build_windows,IST
from core.live_advice import build_live_advice
from core.grounds import validate_grounds,GROUNDS
from core.data_demo import get_demo_snapshot
NOW=datetime(2026,12,18,5,30,tzinfo=IST).timestamp()
def pts(vals,start_h=7,day=18):
    t=datetime(2026,12,day,start_h,tzinfo=IST); return [{"time":"x","timestamp":(t+timedelta(hours=i)).timestamp(),"pm25":v} for i,v in enumerate(vals)]
def test_two_hour_window_uses_three_points():
    w=build_windows(pts([30,60,90]),NOW,2); assert len(w)==1 and w[0]["pm25"]==60.0 and w[0]["hours"]==2
def test_non_consecutive_rejected():
    p=pts([30,60,90]); p[2]["timestamp"]+=3600; assert build_windows(p,NOW,2)==[]
def test_past_windows_excluded():
    assert build_windows(pts([10,10,10]),NOW+3*3600,2)==[]
def test_outside_daylight_rejected():
    assert build_windows(pts([10,10,10],start_h=19),NOW,2)==[]
def _payload(name,vals,start_h=7):
    return {"ground":name,"status":"estimated","model_pm25":vals[0],"provider":"t","model_resolution_note":"g","forecast":pts(vals,start_h),"openaq_observations":[]}
def test_ranking_compares_ground_time_pairs():
    d={"grounds":[_payload("A",[40,50,40,30,20,60]),_payload("B",[60,30,30,30,60,60])],"data_mode":"T","providers":[],"disclaimer":""}
    r=build_live_advice(d,2,NOW); assert r["lowest"]["ground"]=="B" and r["lowest"]["window"]["pm25"]==30.0
def test_no_pick_above_screening_and_no_data_not_picked():
    d={"grounds":[_payload("A",[200,200,200,200]),{"ground":"X","status":"no_data","forecast":[]}],"data_mode":"T","providers":[],"disclaimer":""}
    r=build_live_advice(d,2,NOW); assert r["pick"] is None and r["decision"]=="NO_WINDOW_BELOW_SCREENING"
    assert [g["status"] for g in r["grounds"]]==["estimated","no_data"]
def test_wording_is_neutral():
    r=get_demo_snapshot(2,"low"); assert "GO" not in r["decision"] and "SAFE" not in r["headline"].upper()
def test_demo_scenarios_and_labels():
    assert get_demo_snapshot(2,"low")["pick"] is not None
    assert get_demo_snapshot(2,"elevated")["pick"] is None
    u=get_demo_snapshot(2,"unavailable"); assert u["decision"]=="NO_DATA" and u["data_mode"].startswith("SIMULATED")
def test_grounds_flagged_until_verified():
    assert any("unverified" in i for i in validate_grounds()); assert not any("outside" in i or "duplicates" in i for i in validate_grounds())
    assert "IIT Patna (Bihta)" in [g["name"] for g in GROUNDS]
def test_evaluation_requires_matched_pairs():
    os.environ["CAW_EVAL_DB"]=tempfile.mkdtemp()+"/e.db"
    from core import evaluation as ev
    now=1_800_000_000; ev.record_forecasts([{"ground":"A","forecast":[{"pm25":50,"timestamp":now+3600},{"pm25":50,"timestamp":now-3600}]}],now)
    ev.record_observations([{"ground":"A","name":"S","distance_km":3,"pm25":60,"ts":now+3700,"source":"t"},{"name":"orphan","pm25":1,"ts":now}])
    m=ev.metrics(); assert m["status"]=="insufficient_data" and m["matched_pairs"]==1
