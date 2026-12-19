"""Live air-quality and weather adapters.

Open-Meteo provides gridded model estimates/forecasts, not a local reference monitor.
OpenAQ is optional and supplies station observations when an API key and coverage exist.
OpenWeather supplies a separate weather and air-quality model comparison.
"""
import json, os, time, urllib.parse, urllib.request
import urllib.error
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Lock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .scoring import km
from .station_evidence import MAX_KM, normalize_pm25
from .grounds import GROUNDS  # noqa

UA="ClearAirWindow/2.1 (+local winter practice decision-support)"
_cache = {}
_inflight = {}
_cache_lock = Lock()
CACHE_SECONDS = 300
def _get(url, headers=None, timeout=14):
    req=urllib.request.Request(url,headers={"User-Agent":UA,**(headers or {})})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def _open_meteo(ground):
    tz="auto" if ground.get("custom") else "Asia/Kolkata"
    q=urllib.parse.urlencode({
      "latitude":ground["lat"],"longitude":ground["lon"],
      "current":"pm2_5,pm10,us_aqi,european_aqi",
      "hourly":"pm2_5,pm10,us_aqi,european_aqi",
      "forecast_days":3,"past_hours":24,"timezone":tz
    })
    wq=urllib.parse.urlencode({
      "latitude":ground["lat"],"longitude":ground["lon"],
      "current":"temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,precipitation",
      "hourly":"temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,precipitation",
      "forecast_days":3,"past_hours":24,"timezone":tz
    })
    with ThreadPoolExecutor(max_workers=2) as pool:
      air_task=pool.submit(_get,"https://air-quality-api.open-meteo.com/v1/air-quality?"+q)
      weather_task=pool.submit(_get,"https://api.open-meteo.com/v1/forecast?"+wq)
      air=air_task.result()
      try: weather=weather_task.result()
      except Exception: weather={}
    return air,weather

def _parse_time(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:
        dt=dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()

def _openweather(ground, api_key):
    """Return independently labelled OpenWeather data without exposing the key."""
    if not api_key:
      return {"status":"not_configured","source":"OpenWeather"}
    params={"lat":ground["lat"],"lon":ground["lon"],"appid":api_key}
    base="https://api.openweathermap.org/data/2.5/"
    paths={"weather":"weather","air":"air_pollution","forecast":"air_pollution/forecast"}
    def fetch(path):
      query=urllib.parse.urlencode({**params,**({"units":"metric"} if path=="weather" else {})})
      try: return _get(base+path+"?"+query,timeout=8),None
      except urllib.error.HTTPError as e:
        return {},("unauthorized" if e.code in (401,403) else "rate_limited" if e.code==429 else "unavailable")
      except Exception: return {},"unavailable"
    with ThreadPoolExecutor(max_workers=3) as pool:
      responses=dict(zip(paths,pool.map(fetch,paths.values())))
    issues={name:error for name,(_,error) in responses.items() if error}
    weather=responses["weather"][0]; main=weather.get("main") or {}; wind=weather.get("wind") or {}
    conditions=weather.get("weather") or []
    def air_row(row):
      components=row.get("components") or {}
      return {"timestamp":row.get("dt"),"aqi":(row.get("main") or {}).get("aqi"),
        "pm25":components.get("pm2_5"),"pm10":components.get("pm10")}
    current_rows=responses["air"][0].get("list") or []
    forecast_rows=responses["forecast"][0].get("list") or []
    current=air_row(current_rows[0]) if current_rows else None
    forecast=[air_row(row) for row in forecast_rows if isinstance(row,dict) and row.get("dt")]
    current_weather={"timestamp":weather.get("dt"),"temperature":main.get("temp"),
      "feels_like":main.get("feels_like"),"humidity":main.get("humidity"),
      "wind_kmh":round(wind["speed"]*3.6,1) if isinstance(wind.get("speed"),(int,float)) else None,
      "description":conditions[0].get("description") if conditions else None} if weather else None
    available=bool(current or current_weather or forecast)
    status=("partial" if issues else "ok") if available else ("unauthorized" if "unauthorized" in issues.values() else "unavailable")
    return {"status":status,"source":"OpenWeather","weather":current_weather,"air":current,
      "forecast":forecast,"issues":issues}

def _openaq_near(ground, api_key):
    if not api_key: return {"status":"not_configured","observations":[]}
    params={"coordinates":f'{ground["lat"]:.4f},{ground["lon"]:.4f}',"radius":25000,"limit":100}
    headers={"X-API-Key":api_key}
    rows=[]; candidates=[]; partial=False
    # Locations are returned by ID, so inspect pages before choosing nearby sites.
    for page in range(1,6):
      try:
        data=_get("https://api.openaq.org/v3/locations?"+urllib.parse.urlencode({**params,"page":page}),headers,timeout=6)
      except Exception:
        if page==1: raise
        partial=True; break
      locations=data.get("results") or []
      for loc in locations:
        coords=loc.get("coordinates") or {}; lat,lon=coords.get("latitude"),coords.get("longitude")
        if lat is None or lon is None: continue
        sensors={str(s.get("id")):s for s in (loc.get("sensors") or [])
          if ((s.get("parameter") or {}).get("name") or "").lower() in ("pm25","pm2.5","pm₂.₅")}
        if not sensors or not loc.get("id"): continue
        try: distance=km((ground["lat"],ground["lon"]),(float(lat),float(lon)))
        except (TypeError,ValueError): continue
        if distance<=MAX_KM: candidates.append((distance,loc,lat,lon,sensors))
      if len(locations)<100: break
      if page==5: partial=True
    candidates.sort(key=lambda item:item[0])
    if not candidates: return {"status":"partial" if partial else "no_stations","observations":[]}
    def latest_for(item):
      _,loc,lat,lon,sensors=item
      try: latest=_get(f'https://api.openaq.org/v3/locations/{loc["id"]}/latest',headers,timeout=6)
      except Exception: return [],True
      station_rows=[]
      for m in latest.get("results",[]):
        sid=str(m.get("sensorsId"))
        if sid not in sensors: continue
        dt=(m.get("datetime") or {}).get("utc")
        unit=(sensors[sid].get("parameter") or {}).get("units")
        pm=normalize_pm25(m.get("value"),unit)
        if pm is None or not dt: continue
        pos=m.get("coordinates") or {}
        slat=pos.get("latitude") if pos.get("latitude") is not None else lat
        slon=pos.get("longitude") if pos.get("longitude") is not None else lon
        try:
          ts=_parse_time(dt)
          distance=km((ground["lat"],ground["lon"]),(float(slat),float(slon)))
          if ts>time.time()+300 or distance>MAX_KM: continue
          station_rows.append({"name":loc.get("name") or "OpenAQ station","station_id":sid,
            "location_id":str(loc["id"]),"lat":slat,"lon":slon,"pm25":pm,"ts":ts,
            "quality":1.0,"source":"OpenAQ measured","ground":ground["name"],"parameter":"pm25",
            "distance_km":distance})
        except (TypeError,ValueError): continue
      return station_rows,False
    with ThreadPoolExecutor(max_workers=4) as pool:
      for batch,failed in pool.map(latest_for,candidates[:8]):
        rows.extend(batch); partial=partial or failed
    return {"status":"partial" if partial else "ok" if rows else "no_stations","observations":rows}

def _hourly(air, weather):
    ah=air.get("hourly",{}); wh=weather.get("hourly",{})
    times=ah.get("time",[]); wt=wh.get("time",[])
    widx={t:i for i,t in enumerate(wt)}
    try: tz=ZoneInfo(air.get("timezone") or "Asia/Kolkata")
    except ZoneInfoNotFoundError: tz=timezone.utc
    out=[]
    for i,t in enumerate(times):
      if i>=len(ah.get("pm2_5",[])): continue
      wi=widx.get(t)
      def val(src,key,idx):
        a=src.get(key,[])
        return a[idx] if idx is not None and idx<len(a) else None
      out.append({"time":t,"timestamp":datetime.fromisoformat(t).replace(tzinfo=tz).timestamp(),"pm25":val(ah,"pm2_5",i),
       "pm10":val(ah,"pm10",i),"us_aqi":val(ah,"us_aqi",i),"european_aqi":val(ah,"european_aqi",i),
       "wind_kmh":val(wh,"wind_speed_10m",wi),"wind_direction":val(wh,"wind_direction_10m",wi),
       "humidity":val(wh,"relative_humidity_2m",wi),"temperature":val(wh,"temperature_2m",wi),
       "precipitation":val(wh,"precipitation",wi)})
    return out

def _fetch_group(grounds,include_openweather=True):
    key=os.getenv("OPENAQ_API_KEY","").strip()
    weather_key=os.getenv("OPENWEATHERMAP_API_KEY","").strip() if include_openweather else ""
    result=[]; all_observations=[]; errors=[]
    for ground in grounds:
      try:
        with ThreadPoolExecutor(max_workers=3) as pool:
          model_task=pool.submit(_open_meteo,ground)
          station_task=pool.submit(_openaq_near,ground,key)
          weather_task=pool.submit(_openweather,ground,weather_key)
          try: air,weather=model_task.result(); model_error=None
          except Exception as e: air,weather={},{}; model_error=str(e)[:180]
          try: station_result=station_task.result()
          except Exception as e:
            errors.append("OpenAQ: "+str(e)[:180]); station_result={"status":"unavailable","observations":[]}
          obs=station_result["observations"]; station_status=station_result["status"]
          try: openweather=weather_task.result()
          except Exception: openweather={"status":"unavailable","source":"OpenWeather"}
        if model_error is not None:
          errors.append(f'{ground["name"]}: {model_error}')
          result.append({"ground":ground["name"],"area":ground.get("area",""),"lat":ground["lat"],"lon":ground["lon"],
            "status":"no_data","coord_status":ground.get("coord_status","unverified"),"note":ground.get("note"),
            "custom":bool(ground.get("custom")),"forecast":[],"openaq_observations":obs,"station_status":station_status,"openweather":openweather})
          all_observations.extend(obs)
          continue
        current=air.get("current",{})
        current_pm=current.get("pm2_5")
        current_time=current.get("time")
        forecast=_hourly(air,weather)
        all_observations.extend(obs)
        result.append({"ground":ground["name"],"area":ground.get("area",""),
          "lat":ground["lat"],"lon":ground["lon"],"coord_status":ground.get("coord_status","unverified"),"note":ground.get("note"),"status":"estimated",
          "timezone":air.get("timezone") or "Asia/Kolkata","custom":bool(ground.get("custom")),
          "model_pm25":float(current_pm) if current_pm is not None else None,
          "model_pm10":current.get("pm10"),"us_aqi_model":current.get("us_aqi"),
          "european_aqi_model":current.get("european_aqi"),"model_time":current_time,
          "forecast":forecast,"weather_current":weather.get("current",{}),
          "provider":"Open-Meteo / CAMS-derived model","model_resolution_note":"Grid-cell model; not a ground station measurement.",
          "openaq_observations":obs,"station_status":station_status,"openweather":openweather})
      except Exception as e:
        errors.append(f'{ground["name"]}: {str(e)[:180]}')
        result.append({"ground":ground["name"],"area":ground.get("area",""),
          "lat":ground["lat"],"lon":ground["lon"],"status":"no_data","coord_status":ground.get("coord_status","unverified"),"note":ground.get("note"),
          "custom":bool(ground.get("custom")),
          "forecast":[],"openaq_observations":[]})
    for ground in result: ground["fetched_at"]=time.time()
    return {"grounds":result,"observations":all_observations,"errors":errors,
      "data_mode":"LIVE MODEL + OPTIONAL MEASURED STATIONS",
      "providers":["Open-Meteo Air Quality","Open-Meteo Weather"]+(["OpenAQ"] if key else [])+(["OpenWeather"] if weather_key else []),
      "disclaimer":"Open-Meteo values are gridded model estimates, not local monitor readings. OpenAQ station readings appear separately when available. Forecasts are uncertain; verify local official guidance."}

def _cached_location(ground,force=False,include_openweather=True):
    """Reuse recent provider results when another place is added or refreshed."""
    key=json.dumps([ground,include_openweather],sort_keys=True)
    with _cache_lock:
      entry=_cache.get(key)
      if not force and entry and time.monotonic()-entry[0] < CACHE_SECONDS: return entry[1]
      pending=_inflight.get(key)
      owner=pending is None
      if owner:
        pending=Future()
        _inflight[key]=pending
    if not owner: return pending.result()
    try:
      result=_fetch_group([ground],include_openweather=include_openweather)
      with _cache_lock:
        if result["grounds"][0].get("status")=="estimated":
          if len(_cache)>=64: _cache.pop(next(iter(_cache)))
          _cache[key]=(time.monotonic(),result)
      pending.set_result(result)
      return result
    except Exception as exc:
      pending.set_exception(exc)
      raise
    finally:
      with _cache_lock: _inflight.pop(key,None)

def fetch_live(grounds,force=False,include_openweather=True):
    """Fetch independent locations concurrently while preserving display order."""
    if not grounds:
      return _fetch_group([],include_openweather=include_openweather)
    with ThreadPoolExecutor(max_workers=min(4,len(grounds))) as pool:
      parts=list(pool.map(lambda ground:_cached_location(ground,force,include_openweather),grounds))
    return {**parts[0],
      "grounds":[g for p in parts for g in p["grounds"]],
      "observations":[o for p in parts for o in p["observations"]],
      "errors":[e for p in parts for e in p["errors"]]}
