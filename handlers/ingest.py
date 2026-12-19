"""EventBridge snapshot capture: live provider forecasts -> DynamoDB history."""
import os,time,json,boto3
from decimal import Decimal
from core.live_provider import fetch_live
from core.locations import monitored_locations
TABLE=boto3.resource("dynamodb").Table(os.environ["TABLE"])
def dec(v):
 if isinstance(v,float): return Decimal(str(v))
 if isinstance(v,dict): return {k:dec(x) for k,x in v.items() if x is not None}
 if isinstance(v,list): return [dec(x) for x in v if x is not None]
 return v
def handler(event,context):
 data=fetch_live(monitored_locations()); now=int(time.time()); count=0; station_count=0
 for g in data["grounds"]:
  if g.get("status")!="estimated": continue
  # The dashboard can read the latest complete snapshot after each scheduled run.
  TABLE.put_item(Item={"pk":"SNAPSHOT#"+g["ground"],"sk":"LATEST","fetched_at":int(g.get("fetched_at",now)),
    "ground_data":dec(g),"ttl":now+6*3600})
  for f in g.get("forecast",[]):
   if f.get("pm25") is None or int(f["timestamp"])<=now: continue
   item={"pk":"FORECAST#"+g["ground"],"sk":str(int(f["timestamp"]))+"#"+str(now),
    "ground":g["ground"],"issued_ts":now,"target_ts":int(f["timestamp"]),
    "predicted_pm25":Decimal(str(f["pm25"])),"model":"Open-Meteo",
    "weather":dec({k:f.get(k) for k in ("wind_kmh","wind_direction","humidity","temperature","precipitation")}),
    "source":"CAMS-derived gridded forecast","ttl":now+60*86400}
   TABLE.put_item(Item=item); count+=1
 for r in data["observations"]:
  # Partition by ground; include station identity in the sort key so simultaneous
  # readings from distinct stations cannot overwrite one another.
  ground = r.get("ground")
  station_id = str(r.get("station_id") or r.get("name") or "unknown-station")
  if not ground or r.get("pm25") is None or r.get("ts") is None or r.get("distance_km") is None:
   continue
  observed_ts = int(r["ts"])
  TABLE.put_item(Item={"pk":"OBS#"+ground,
   "sk":station_id+"#"+str(observed_ts),"ground":ground,
   "observed_ts":observed_ts,"pm25":Decimal(str(r["pm25"])),
   "station":r.get("name",""),"station_id":station_id,
   "distance_km":Decimal(str(r["distance_km"])),
   "latitude":Decimal(str(r["lat"])) if r.get("lat") is not None else None,
   "longitude":Decimal(str(r["lon"])) if r.get("lon") is not None else None,
   "parameter":r.get("parameter","pm25"),"source":r.get("source","OpenAQ measured"),
   "ttl":now+60*86400}); station_count+=1
 # Compute once per scheduled run so dashboard requests stay fast.
 from handlers.api import dynamo_metrics
 evaluation=dynamo_metrics(TABLE,now)
 if evaluation.get("status")!="unavailable":
  TABLE.put_item(Item={"pk":"METRICS#GLOBAL","sk":"LATEST","evaluated_at":now,
    "result":dec(evaluation),"ttl":now+86400})
 return {"stored_forecast_points":count,"stored_station_observations":station_count,
  "provider_errors":data["errors"]}
