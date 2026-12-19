"""Evidence-aware air-quality estimation and practice-window ranking."""
import math, statistics, time
from datetime import datetime, timezone

BANDS = [(30,"Good"),(60,"Satisfactory"),(90,"Moderate"),(120,"Poor"),(250,"Very Poor"),(float("inf"),"Severe")]
FRESH_HOURS, MAX_AGE_HOURS, MAX_DISTANCE_KM = 3.0, 18.0, 35.0
PRACTICE_TARGET_PM25, CAUTION_PM25 = 60.0, 90.0

def category(pm25):
    return next(label for limit,label in BANDS if float(pm25) <= limit)

def km(a,b):
    la1,lo1,la2,lo2=map(math.radians,(a[0],a[1],b[0],b[1]))
    h=math.sin((la2-la1)/2)**2+math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 6371.0088*2*math.asin(min(1,math.sqrt(h)))

def valid(r):
    try:
        v,lat,lon,ts=float(r["pm25"]),float(r["lat"]),float(r["lon"]),float(r["ts"])
        return math.isfinite(v) and 0<=v<=2000 and -90<=lat<=90 and -180<=lon<=180 and ts>0
    except (KeyError,TypeError,ValueError): return False

def estimate(ground,readings,now=None):
    now=now or time.time(); pts=[]
    for r in readings:
        if not valid(r): continue
        age=max(0,(now-float(r["ts"]))/3600)
        dist=km((ground["lat"],ground["lon"]),(r["lat"],r["lon"]))
        if age>MAX_AGE_HOURS or dist>MAX_DISTANCE_KM: continue
        quality=max(.25,min(1,float(r.get("quality",.85))))
        weight=math.exp(-age/FRESH_HOURS)*math.exp(-dist/12)*quality
        pts.append((weight,r,age,dist))
    if not pts: return None,0,None
    total=sum(x[0] for x in pts)
    mean=sum(w*float(r["pm25"]) for w,r,_,_ in pts)/total
    vals=sorted((float(r["pm25"]),w) for w,r,_,_ in pts)
    accum=0; median=vals[-1][0]
    for value,w in vals:
        accum+=w
        if accum>=total/2: median=value; break
    pm=.65*mean+.35*median if len(pts)>=3 else mean
    best=max(pts,key=lambda x:x[0]); _,r,age,dist=best
    spread=statistics.pstdev([float(x[1]["pm25"]) for x in pts]) if len(pts)>1 else 0
    confidence=min(.99,.38*math.exp(-dist/10)+.30*math.exp(-age/5)+.20*min(1,len(pts)/3)+.12*math.exp(-spread/120))
    evidence={"station":r.get("name","Nearby station"),"distance_km":round(dist,2),
      "age_hours":round(age,2),"stations_used":len(pts),"spread_pm25":round(spread,1),
      "source":r.get("source","unknown"),
      "observed_at":datetime.fromtimestamp(float(r["ts"]),timezone.utc).isoformat()}
    return round(pm,1),round(confidence,2),evidence
