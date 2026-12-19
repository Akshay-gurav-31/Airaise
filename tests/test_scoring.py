import time
from core.scoring import category,estimate
from core.data_demo import get_demo_snapshot
def test_india_pm25_bands():
 assert [category(x) for x in (20,45,80,110,180,300)]==["Good","Satisfactory","Moderate","Poor","Very Poor","Severe"]
def test_stale_distant_reduces_confidence():
 now=time.time(); g={"lat":25.6,"lon":85.1}
 near=[{"name":"near","lat":25.601,"lon":85.101,"pm25":100,"ts":now-600,"quality":1}]
 far=[{"name":"far","lat":25.9,"lon":85.5,"pm25":100,"ts":now-8*3600,"quality":1}]
 assert estimate(g,near,now)[1]>estimate(g,far,now)[1]
def test_invalid_and_old_readings_rejected():
 now=time.time(); g={"lat":25.6,"lon":85.1}
 assert estimate(g,[{"lat":999,"lon":0,"pm25":-4,"ts":now}],now)[0] is None
 assert estimate(g,[{"lat":25.6,"lon":85.1,"pm25":10,"ts":now-30*3600}],now)[0] is None
def test_demo_mode_is_explicitly_labelled():
 d=get_demo_snapshot()
 assert d["data_mode"].startswith("SIMULATED")
 assert "simulated" in d["disclaimer"].lower()
