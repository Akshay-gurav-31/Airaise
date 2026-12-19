"""Forecast ledger and honest validation. Only genuine forecasts (target in the future when issued) are stored;
observations carry ground, station and distance so they can be matched. Metrics need MIN_PAIRS or report insufficient data."""
import sqlite3,os,time,math
from datetime import datetime,timezone
MIN_PAIRS=30; MATCH_S=1800; MAX_STATION_KM=25
def connect():
    db=os.getenv("CAW_EVAL_DB","data/evaluation.sqlite3"); os.makedirs(os.path.dirname(db) or ".",exist_ok=True); c=sqlite3.connect(db)
    c.execute("CREATE TABLE IF NOT EXISTS forecasts(id INTEGER PRIMARY KEY,ground TEXT,target_ts INTEGER,issued_ts INTEGER,predicted_pm25 REAL,model TEXT,UNIQUE(ground,target_ts,issued_ts))")
    c.execute("CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY,ground TEXT,station TEXT,distance_km REAL,observed_ts INTEGER,pm25 REAL,source TEXT,UNIQUE(ground,station,observed_ts))")
    return c
def record_forecasts(grounds,now=None):
    now=int(now or time.time())
    with connect() as c:
        for g in grounds:
            for h in g.get("forecast",[]):
                if h.get("pm25") is None or int(h["timestamp"])<=now: continue   # analysis hours are not forecasts
                c.execute("INSERT OR IGNORE INTO forecasts(ground,target_ts,issued_ts,predicted_pm25,model) VALUES(?,?,?,?,?)",(g["ground"],int(h["timestamp"]),now,float(h["pm25"]),"Open-Meteo"))
def record_observations(rows):
    with connect() as c:
        for r in rows:
            # Missing distance is unknown, not zero kilometres; do not let it
            # qualify as representative station evidence.
            if not r.get("ground") or r.get("distance_km") is None or r.get("pm25") is None or r.get("ts") is None: continue
            station_id=str(r.get("station_id") or r.get("name") or "")
            if not station_id: continue
            c.execute("INSERT OR IGNORE INTO observations(ground,station,distance_km,observed_ts,pm25,source) VALUES(?,?,?,?,?,?)",
              (r["ground"],station_id,float(r["distance_km"]),int(r["ts"]),float(r["pm25"]),r.get("source","OpenAQ")))
def metrics():
    with connect() as c:
        candidates=c.execute("""SELECT f.predicted_pm25,o.pm25,o.station,f.target_ts,f.issued_ts,o.observed_ts,f.ground
          FROM forecasts f JOIN observations o ON o.ground=f.ground
          WHERE ABS(f.target_ts-o.observed_ts)<=? AND f.issued_ts<o.observed_ts AND o.distance_km<=?""",(MATCH_S,MAX_STATION_KM)).fetchall()
    # One-to-one nearest-time matching prevents one monitor reading from inflating
    # the validation sample by matching several forecast snapshots.
    candidates=sorted(candidates,key=lambda r:(abs(r[3]-r[5]),-r[4]))
    used_obs=set(); used_forecasts=set(); rows=[]
    for r in candidates:
        obs_key=(r[2],r[5]); forecast_key=(r[6],r[3],r[4])
        if obs_key in used_obs or forecast_key in used_forecasts: continue
        used_obs.add(obs_key); used_forecasts.add(forecast_key); rows.append(r)
    n=len(rows); stations=len({r[2] for r in rows})
    if n<MIN_PAIRS:
        return {"status":"insufficient_data","matched_pairs":n,"stations":stations,"needed":MIN_PAIRS,
          "message":f"Only {n} matched forecast–observation pairs so far; at least {MIN_PAIRS} are needed before any error figures are shown."}
    e=[r[0]-r[1] for r in rows]; ts=[r[3] for r in rows]; d=lambda t:datetime.fromtimestamp(t,timezone.utc).date().isoformat()
    return {"status":"evaluated","matched_pairs":n,"stations":stations,"date_from":d(min(ts)),"date_to":d(max(ts)),
      "mae":round(sum(abs(x) for x in e)/n,2),"rmse":round(math.sqrt(sum(x*x for x in e)/n),2),"bias":round(sum(e)/n,2),
      "note":"Gridded model forecasts vs later station measurements within 30 minutes and 25 km; grid/station mismatch and sensor error remain."}
