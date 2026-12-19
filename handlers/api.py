"""Live advice API and evidence-gated DynamoDB forecast evaluation."""
import json, os, logging, math, base64, time
from bisect import bisect_left, bisect_right
from datetime import datetime, timezone
import boto3
from boto3.dynamodb.conditions import Key, Attr
from core.data import get_snapshot
from core.locations import monitored_locations
from core.weather_tiles import weather_tile, provider_status

MIN_PAIRS = 30
MATCH_SECONDS = 1800
MAX_STATION_KM = 25.0
EVALUATION_DAYS = 7

def _query_all(table, pk, sort_range=None, observed_since=None):
    rows=[]; kwargs={"KeyConditionExpression":Key("pk").eq(pk)}
    if sort_range:
        kwargs["KeyConditionExpression"] &= Key("sk").between(*sort_range)
    if observed_since is not None:
        kwargs["FilterExpression"] = Attr("observed_ts").gte(observed_since)
    while True:
        page=table.query(**kwargs); rows.extend(page.get("Items",[]))
        key=page.get("LastEvaluatedKey")
        if not key: break
        kwargs["ExclusiveStartKey"]=key
    return rows

def _match_pairs(forecasts, observations):
    candidates=[]; by_ground={}
    for o in observations:
        try:
            observed=int(o["observed_ts"]); distance=float(o.get("distance_km",9999)); actual=float(o["pm25"])
            station=str(o.get("station_id") or o.get("station") or "unknown")
            if not 0 <= distance <= MAX_STATION_KM: continue
            by_ground.setdefault(o["ground"],[]).append((observed,distance,actual,station))
        except (KeyError,TypeError,ValueError): continue
    for rows in by_ground.values(): rows.sort(key=lambda row:row[0])
    times={ground:[row[0] for row in rows] for ground,rows in by_ground.items()}
    for f in forecasts:
        try:
            target=int(f["target_ts"]); issued=int(f["issued_ts"])
            predicted=float(f["predicted_pm25"]); ground=f["ground"]
        except (KeyError,TypeError,ValueError): continue
        stamps=times.get(ground,[]); rows=by_ground.get(ground,[])
        for observed,distance,actual,station in rows[bisect_left(stamps,target-MATCH_SECONDS):bisect_right(stamps,target+MATCH_SECONDS)]:
            if issued >= observed: continue
            delta=abs(target-observed)
            if delta <= MATCH_SECONDS:
                candidates.append((delta,ground,station,observed,issued,target,predicted,actual))
    candidates.sort(key=lambda x:(x[0],-x[4]))
    used_obs=set(); used_forecasts=set(); matched=[]
    for row in candidates:
        _,ground,station,observed,issued,target,predicted,actual=row
        obs_key=(station,observed); forecast_key=(ground,target,issued)
        if obs_key in used_obs or forecast_key in used_forecasts: continue
        used_obs.add(obs_key); used_forecasts.add(forecast_key)
        matched.append((predicted,actual,station,target))
    return matched

def dynamo_metrics(table=None, now=None):
    """Match each observation to at most one matured forecast; fail closed below 30 pairs."""
    try:
        table=table or boto3.resource("dynamodb").Table(os.environ["TABLE"])
        now=int(time.time() if now is None else now); since=now-EVALUATION_DAYS*86400
        forecasts=[]; observations=[]
        for g in monitored_locations():
            name=g["name"]
            forecasts.extend(_query_all(table,"FORECAST#"+name,(str(since)+"#",str(now)+"#~")))
            observations.extend(_query_all(table,"OBS#"+name,observed_since=since))
        matched=_match_pairs(forecasts,observations)
        n=len(matched); stations=len({r[2] for r in matched})
        if n < MIN_PAIRS:
            return {"status":"insufficient_data","matched_pairs":n,"stations":stations,"needed":MIN_PAIRS,
                "date_from":None,"date_to":None,
                "message":f"{n} unique matched pairs across {stations} stations. At least {MIN_PAIRS} are required before publishing error metrics."}
        errors=[p-a for p,a,_,_ in matched]; targets=[r[3] for r in matched]
        day=lambda t:datetime.fromtimestamp(t,timezone.utc).date().isoformat()
        return {"status":"evaluated","matched_pairs":n,"stations":stations,
            "date_from":day(min(targets)),"date_to":day(max(targets)),
            "mae":round(sum(abs(x) for x in errors)/n,2),
            "rmse":round(math.sqrt(sum(x*x for x in errors)/n),2),
            "bias":round(sum(errors)/n,2),"match_tolerance_minutes":30,"evaluation_days":EVALUATION_DAYS,
            "max_station_distance_km":MAX_STATION_KM,
            "note":"Unique matured gridded forecasts matched to later physical station observations within 30 minutes and 25 km. Spatial representativeness and monitor uncertainty remain."}
    except Exception:
        logging.getLogger("caw").exception("DynamoDB evaluation unavailable")
        return {"status":"unavailable","matched_pairs":0,"stations":0,
            "message":"Historical evaluation is temporarily unavailable."}

def latest_metrics():
    try:
        table=boto3.resource("dynamodb").Table(os.environ["TABLE"])
        item=table.get_item(Key={"pk":"METRICS#GLOBAL","sk":"LATEST"}).get("Item")
        return json.loads(json.dumps(item["result"],default=float)) if item else {"status":"insufficient_data","matched_pairs":0,"stations":0,
            "message":"Scheduled evaluation has not run yet."}
    except Exception:
        logging.getLogger("caw").exception("Scheduled evaluation unavailable")
        return {"status":"unavailable","message":"Historical evaluation is temporarily unavailable."}

def handler(event,context):
    try:
        params=event.get("queryStringParameters") or {}
        path=event.get("rawPath","")
        if path.endswith("/health"):
            return {"statusCode":200,"headers":{"content-type":"application/json","access-control-allow-origin":os.getenv("WEB_ORIGIN","*")},
                "body":json.dumps(provider_status())}
        if "/ow-tile/" in path:
            code,body,ctype=weather_tile(path)
            return {"statusCode":code,"headers":{"content-type":ctype},"isBase64Encoded":True,"body":base64.b64encode(body).decode("ascii")}
        if path.endswith("/locations/reverse"):
            from core.locations import reverse_location_response
            status,result=reverse_location_response(params.get("lat"),params.get("lon"))
            return {"statusCode":status,"headers":{"content-type":"application/json","access-control-allow-origin":os.getenv("WEB_ORIGIN","*"),"cache-control":"no-store"},
                "body":json.dumps(result)}
        if path.endswith("/locations/search"):
            from core.locations import search_locations
            return {"statusCode":200,"headers":{"content-type":"application/json","access-control-allow-origin":os.getenv("WEB_ORIGIN","*")},
                "body":json.dumps({"results":search_locations(params.get("q",""))})}
        from core.locations import validate_locations
        try:
            custom=validate_locations(json.loads(params.get("locations","[]")))
            focus=validate_locations([json.loads(params["focus"])])[0] if "focus" in params else None
            scope=params.get("scope","all")
            if scope not in ("all","saved"): raise ValueError("Unknown comparison scope.")
        except (ValueError,TypeError):
            return {"statusCode":400,"headers":{"content-type":"application/json","access-control-allow-origin":os.getenv("WEB_ORIGIN","*")},
                "body":json.dumps({"error":"invalid_locations"})}
        try: hours=int(params.get("hours",2))
        except (ValueError,TypeError): hours=0
        if hours not in (1,2,3):
            return {"statusCode":400,"headers":{"content-type":"application/json","cache-control":"no-store"},
                "body":json.dumps({"error":"invalid_duration","message":"Choose a practice duration of 1, 2 or 3 hours."})}
        mode=(params.get("mode") or "live").lower()
        if mode!="live":
            return {"statusCode":400,"headers":{"content-type":"application/json","access-control-allow-origin":os.getenv("WEB_ORIGIN","*")},
                "body":json.dumps({"error":"live_only","message":"Only live data is available."})}
        result=get_snapshot(hours,mode,"",custom,params.get("refresh")=="1",focus,scope)
        if os.getenv("TABLE"): result["evaluation"]=latest_metrics()
        return {"statusCode":200,"headers":{"content-type":"application/json","access-control-allow-origin":os.getenv("WEB_ORIGIN","*"),"cache-control":"no-store"},"body":json.dumps(result,default=str)}
    except Exception:
        logging.getLogger("caw").exception("advice request failed")
        return {"statusCode":503,"headers":{"content-type":"application/json","cache-control":"no-store"},
            "body":json.dumps({"error":"live_data_unavailable","message":"Air-quality data is temporarily unavailable. Please try again shortly."})}
