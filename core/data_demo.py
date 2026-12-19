"""Labelled SIMULATED scenarios, run through the same engine as live data. Never real measurements."""
import time,math
from datetime import datetime,timedelta
from .grounds import GROUNDS
from .windows import IST
from .live_advice import build_live_advice
SCEN={"low":35,"elevated":150,"unavailable":None}
def _fc(level,factor,now):
    t=datetime.fromtimestamp(now,IST).replace(minute=0,second=0,microsecond=0)+timedelta(hours=1); out=[]
    for i in range(48):
        x=t+timedelta(hours=i); h=x.hour
        shape=1+.5*max(0,1-abs(h-7)/4)+.4*max(0,1-abs(h-22)/5)-.45*max(0,1-abs(h-15)/4)
        out.append({"time":x.replace(tzinfo=None).isoformat(),"timestamp":x.timestamp(),"pm25":round(level*factor*shape,1),"wind_kmh":6,"humidity":60,"temperature":16,"precipitation":0})
    return out
def get_demo_snapshot(hours=2,scenario="elevated",now=None):
    now=now or time.time(); level=SCEN.get(scenario,150); gs=[]
    for i,g in enumerate(GROUNDS):
        b={"ground":g["name"],"area":g["area"],"lat":g["lat"],"lon":g["lon"],"coord_status":g["coord_status"],"note":g["note"]}
        if level is None: gs.append({**b,"status":"no_data","forecast":[]}); continue
        f=_fc(level,1+.06*i,now)
        gs.append({**b,"status":"estimated","model_pm25":f[0]["pm25"],"model_pm10":None,"us_aqi_model":None,"model_time":None,"provider":"Simulated fixture",
          "model_resolution_note":"Simulated values.","forecast":f,"weather_current":{"wind_speed_10m":6,"relative_humidity_2m":60},
          "openaq_observations":[{"name":"Simulated monitor","distance_km":2.4+i,"pm25":level*1.05,"ts":now-1.2*3600,"source":"DEMO_FIXTURE"}]})
    r=build_live_advice({"grounds":gs,"data_mode":"SIMULATED DEMO — NOT REAL MEASUREMENTS","providers":["Local fixtures"],
      "disclaimer":"Simulated scenario for demonstration. Not live data. Never use it for real decisions."},hours,now)
    r["scenario"]=scenario; r["evaluation"]={"status":"demo_only","matched_pairs":0,"message":"Validation is not computed on simulated data."}; return r
