"""Decision layer: ranks every (ground, future window) pair by forecast PM2.5.
Roles of sources: the model forecast ranks windows; station measurements are shown separately,
flag disagreement/staleness, and feed validation. They do not alter the ranking."""
import time
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .windows import build_windows,IST
from .scoring import category
from .grounds import validate_grounds
from .station_evidence import station_evidence, NEAR_KM
TARGET=60.0; FRESH_H=3.0
def _flags(g,st,now,tz=IST):
    f=[]; mt=g.get("model_time")
    try:
        if mt and (now-datetime.fromisoformat(mt).replace(tzinfo=tz).timestamp())/3600>FRESH_H: f.append("The model's current valid time is over 3 hours old.")
    except ValueError: f.append("Model update time unreadable.")
    if not st: f.append("No station measurements returned: this forecast is model-only and unchecked against monitors.")
    elif all(s["stale"] for s in st): f.append("All station readings are older than 3 hours.")
    fresh=[s for s in st if not s["stale"] and s["distance_km"]<=NEAR_KM]
    if fresh and g.get("model_pm25"):
        d=abs(fresh[0]["value"]-g["model_pm25"])/max(fresh[0]["value"],1)
        if d>.5: f.append(f'Model ({round(g["model_pm25"])}) and nearest fresh station ({fresh[0]["value"]}) differ by over 50%.')
    return f
def build_live_advice(payload,hours=2,now=None):
    now=now or time.time(); hours=max(1,min(4,int(hours))); out=[]; combos=[]
    for g in payload["grounds"]:
        base={"ground":g["ground"],"area":g.get("area"),"lat":g.get("lat"),"lon":g.get("lon"),"coord_status":g.get("coord_status","unverified"),"coord_note":g.get("note"),"custom":bool(g.get("custom")),"timezone":g.get("timezone") or ("UTC" if g.get("custom") else "Asia/Kolkata"),"openweather":g.get("openweather")}
        try: tz=ZoneInfo(base["timezone"])
        except (ZoneInfoNotFoundError,TypeError): tz=IST
        st,evidence=station_evidence(g.get("openaq_observations",[]),now,tz,g.get("station_status","no_stations"))
        base.update({"station_observations":st,"station_evidence":evidence,"quality_flags":_flags(g,st,now,tz)})
        base["forecast_fetched_at"]=g.get("fetched_at")
        if g.get("status")!="estimated" or not g.get("forecast") or g.get("model_pm25") is None:
            out.append({**base,"status":"no_data","caveat":"Forecast unavailable for this ground. Missing data is not clean air."}); continue
        ws=sorted(build_windows(g["forecast"],now,hours,tz=tz),key=lambda w:(w["pm25"],w["start"]))
        now_pm=float(g["model_pm25"])
        out.append({**base,"status":"estimated","pm25_now":round(now_pm,1),"pm10_now":g.get("model_pm10"),"category":category(now_pm),
          "us_aqi_model":g.get("us_aqi_model"),"european_aqi_model":g.get("european_aqi_model"),"model_time":g.get("model_time"),"source":g["provider"],"model_resolution_note":g["model_resolution_note"],
          "weather_current":g.get("weather_current",{}),"history":[p for p in g["forecast"] if p.get("timestamp") is not None and p.get("timestamp",0)<=now][-24:],"forecast":[p for p in g["forecast"] if p.get("timestamp",0)>now][:72],"best_window":ws[0] if ws else None,"windows":ws[:5],"station_observations":st,"quality_flags":_flags(g,st,now,tz)})
        combos+=[{"ground":g["ground"],"area":g.get("area"),"coord_status":base["coord_status"],"site_verified":base["coord_status"]=="verified","comparison_status":"venue_verified" if base["coord_status"]=="verified" else "provisional_location","station_evidence":evidence,"pm25_now":round(now_pm,1),"window":w} for w in ws]
    combos.sort(key=lambda c:(c["window"]["pm25"],c["window"]["start"],c["ground"]))
    low=combos[0] if combos else None; pick=low if low and low["window"]["pm25"]<=TARGET else None
    if pick: dec,head="LOWEST_FORECAST_WINDOW","Lowest forecast window found"
    elif low: dec,head="NO_WINDOW_BELOW_SCREENING","No forecast window below the project screening level"
    else: dec,head="NO_DATA","No usable forecast window"
    L=low["window"] if low else None
    summ=(f'{low["ground"]}, {L["start_label"]}–{L["end_label"]}: forecast mean {L["pm25"]} µg/m³ over {hours} h'
      +(" (below" if pick else " (above")+f" the {int(TARGET)} µg/m³ project screening level, which is not medical clearance). Check official readings first."
      ) if low else "No future daylight window could be built from the available forecast. Check again later."
    return {"generated_at":datetime.fromtimestamp(now,IST).isoformat(),"timezone":"Asia/Kolkata","decision":dec,"headline":head,"summary":summ,
      "duration_hours":hours,"pick":pick,"lowest":low,"ranking":combos[:8],"grounds":sorted([x for x in out if x["status"]=="estimated"],key=lambda x:(x["best_window"] or {"pm25":1e9})["pm25"])+[x for x in out if x["status"]!="estimated"],
      "data_mode":payload["data_mode"],"providers":payload["providers"],"disclaimer":payload["disclaimer"],
      "grounds_check":validate_grounds([{"name":g["ground"],"lat":g["lat"],"lon":g["lon"],"coord_status":g["coord_status"]} for g in out],bounds=None),"site_validation":{"verified_grounds":sum(1 for g in out if g.get("coord_status")=="verified"),"total_grounds":len(out),"all_sites_verified":bool(out) and all(g.get("coord_status")=="verified" for g in out),"message":"Ground coordinates are provisional until each exact practice area is confirmed."},"thresholds":{"screening_pm25":TARGET,"unit":"µg/m³","not_a_medical_clearance":True}}
