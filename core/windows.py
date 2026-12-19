"""Practice windows from hourly forecast points. A d-hour window needs d+1 consecutive hourly points
(e.g. 07:00, 08:00, 09:00 for 07-09); its value is their mean. Past windows are never returned."""
from datetime import datetime
from zoneinfo import ZoneInfo
from .scoring import category
IST=ZoneInfo("Asia/Kolkata")
def _mean(v):
    v=[x for x in v if x is not None]; return round(sum(v)/len(v),1) if v else None
def build_windows(points,now_ts,hours=2,day_start=6,day_end=18,tz=IST):
    pts=sorted((p for p in points if p.get("pm25") is not None and p.get("timestamp")),key=lambda p:p["timestamp"])
    n=hours+1; out=[]
    for i in range(len(pts)-n+1):
        seg=pts[i:i+n]
        if any(abs(seg[k+1]["timestamp"]-seg[k]["timestamp"]-3600)>60 for k in range(n-1)): continue
        if seg[0]["timestamp"]<=now_ts: continue          # must start in the future
        s=datetime.fromtimestamp(seg[0]["timestamp"],tz); e=datetime.fromtimestamp(seg[-1]["timestamp"],tz)
        if s.hour<day_start or e.hour+e.minute/60>day_end or s.date()!=e.date(): continue
        pm=sum(float(p["pm25"]) for p in seg)/n
        out.append({"start":s.isoformat(),"end":e.isoformat(),"start_label":s.strftime("%a %d %b, %I:%M %p"),
          "end_label":e.strftime("%I:%M %p"),"hours":hours,"pm25":round(pm,1),"peak_pm25":round(max(float(p["pm25"]) for p in seg),1),
          "category":category(pm),"wind_kmh":_mean([p.get("wind_kmh") for p in seg]),"humidity":_mean([p.get("humidity") for p in seg]),
          "temperature":_mean([p.get("temperature") for p in seg]),"precipitation_mm":round(sum((p.get("precipitation") or 0) for p in seg),1)})
    return out
