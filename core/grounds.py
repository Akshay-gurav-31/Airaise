"""Practice-ground registry. coord_status: 'approximate' = public-source campus point, 'unverified' = placeholder.
Nothing here is surveyed: confirm each point on the map link in the dashboard before relying on it."""
from .scoring import km
import math
BBOX=(25.30,25.90,84.60,85.50)  # lat_min, lat_max, lon_min, lon_max (Patna region)
GROUNDS=[
 {"name":"Gandhi Maidan Nets","lat":25.6120,"lon":85.1440,"area":"Central Patna","coord_status":"unverified","note":"Placeholder near Gandhi Maidan; confirm the exact nets."},
 {"name":"NIT Patna (Ashok Rajpath)","lat":25.6106,"lon":85.1417,"area":"Ashok Rajpath","coord_status":"approximate","note":"Campus-level point from a public reference; confirm the exact sports ground."},
 {"name":"IIT Patna (Bihta)","lat":25.5809,"lon":84.8363,"area":"Bihta, ~30 km west","coord_status":"approximate","note":"Campus-level point from a public reference (replaces the old mislabelled 'NIT Patna' Bihta point)."},
 {"name":"Kankarbagh Practice Field","lat":25.5941,"lon":85.1636,"area":"Kankarbagh","coord_status":"unverified","note":"Placeholder; confirm the exact field."},
 {"name":"Riverside Turf","lat":25.5700,"lon":85.2000,"area":"Ganga riverfront","coord_status":"unverified","note":"Illustrative point, not a confirmed venue."}]
def validate_grounds(grounds=GROUNDS, bounds=BBOX):
    issues=[]
    def valid_coordinates(g):
        try:
            return math.isfinite(g["lat"]) and math.isfinite(g["lon"]) and -90<=g["lat"]<=90 and -180<=g["lon"]<=180
        except (KeyError, TypeError, ValueError):
            return False
    for i,g in enumerate(grounds):
        if not valid_coordinates(g):
            issues.append(f'{g["name"]}: invalid coordinates')
            continue
        if bounds and not (bounds[0]<=g["lat"]<=bounds[1] and bounds[2]<=g["lon"]<=bounds[3]):
            issues.append(f'{g["name"]}: outside configured region')
        if g.get("coord_status")!="verified": issues.append(f'{g["name"]}: coordinates {g.get("coord_status","unverified")}')
        for h in grounds[:i]:
            if not valid_coordinates(h): continue
            if km((g["lat"],g["lon"]),(h["lat"],h["lon"]))<0.15: issues.append(f'{g["name"]} duplicates {h["name"]}')
    return issues
