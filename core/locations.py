"""Location search and validation for locally saved places."""
import math
import urllib.parse
import urllib.request
import urllib.error
import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
import unicodedata
import os
from concurrent.futures import ThreadPoolExecutor
from .scoring import km

MAX_CUSTOM = 5

def validate_locations(items, existing=()):
    if not isinstance(items, list) or len(items) > MAX_CUSTOM:
        raise ValueError("Add up to five custom locations.")
    names = {g["name"].casefold() for g in existing}
    result = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid location.")
        name = str(item.get("name", "")).strip()
        if not name or len(name) > 80 or name.casefold() in names:
            raise ValueError("Use a unique location name of up to 80 characters.")
        try:
            lat, lon = float(item["lat"]), float(item["lon"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Enter valid latitude and longitude.") from None
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Latitude must be between -90 and 90 and longitude between -180 and 180.")
        names.add(name.casefold())
        device = item.get("device") is True
        result.append({"name": name, "lat": lat, "lon": lon,
            "area": str(item.get("area", "Custom location"))[:100],
            "coord_status": "device estimate" if device else "user supplied", "custom": True,
            "note": ("Device location is approximate. Confirm the exact practice area on the map." if device else
                     "Coordinates supplied by the user. Confirm the exact practice area on the map.")})
    return result

class LocationLookupUnavailable(Exception):
    """The city lookup provider could not be reached or is not configured."""

def monitored_locations():
    """Locations explicitly configured for scheduled collection, anywhere in the world."""
    try:
        return validate_locations(json.loads(os.getenv("CAW_MONITORED_LOCATIONS", "[]")))
    except (TypeError, ValueError):
        raise ValueError("CAW_MONITORED_LOCATIONS must be a valid location list.") from None

@lru_cache(maxsize=512)
def _reverse_weather(lat, lon, key):
    params = urllib.parse.urlencode({"lat": lat, "lon": lon, "limit": 5, "appid": key})
    try:
        with urllib.request.urlopen("https://api.openweathermap.org/geo/1.0/reverse?" + params, timeout=6) as response:
            rows = json.load(response)
        if not isinstance(rows, list):
            raise ValueError("Unexpected response")
    except (OSError, ValueError, TypeError):
        raise LocationLookupUnavailable("City lookup is temporarily unavailable.") from None
    return rows

def reverse_location(lat, lon):
    """Find a nearby named city while keeping the caller's device coordinates unchanged."""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        raise ValueError("Enter valid latitude and longitude.") from None
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Enter valid latitude and longitude.")
    key = os.getenv("OPENWEATHERMAP_API_KEY", "").strip()
    if not key:
        raise LocationLookupUnavailable("City lookup is not configured.")
    candidates = []
    for row in _reverse_weather(round(lat, 4), round(lon, 4), key):
        try:
            name = str(row["name"]).strip()[:80]
            rlat, rlon = float(row["lat"]), float(row["lon"])
            if not name or not (math.isfinite(rlat) and math.isfinite(rlon) and -90 <= rlat <= 90 and -180 <= rlon <= 180):
                continue
            distance = km((lat, lon), (rlat, rlon))
            candidates.append((distance, name, row))
        except (KeyError, TypeError, ValueError):
            continue
    if not candidates:
        return None
    distance, name, row = min(candidates, key=lambda item: item[0])
    if distance > 50:
        return None
    area = ", ".join(str(row[k]) for k in ("state", "country") if row.get(k))
    return {"name": name, "area": area[:100], "nearby": distance > 5}

def reverse_location_response(lat, lon):
    try:
        location = reverse_location(lat, lon)
    except ValueError:
        return 400, {"error": "invalid_coordinates"}
    except LocationLookupUnavailable:
        return 503, {"error": "city_lookup_unavailable"}
    if location is None:
        return 404, {"error": "city_not_found"}
    return 200, {"location": location}

@lru_cache(maxsize=512)
def _search(query, count=8):
    params = urllib.parse.urlencode({"name": query, "count": count, "language": "en", "format": "json"})
    with urllib.request.urlopen("https://geocoding-api.open-meteo.com/v1/search?" + params, timeout=12) as response:
        return json.load(response).get("results", [])

def _normalized(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))

def _postal_query(query):
    """Recognise PINs, ZIPs and explicitly country-qualified postal codes."""
    code = query.strip().upper()
    country = None
    prefix = re.fullmatch(r"([A-Z]{2})[ ,]+(.+)", code)
    suffix = re.fullmatch(r"(.+?)[ ,]+([A-Z]{2})", code)
    if prefix:
        country, code = prefix.groups()
    elif suffix:
        code, country = suffix.groups()
    if re.fullmatch(r"[0-9]{6}", code):
        country = country or "IN"
    elif re.fullmatch(r"[0-9]{5}(?:-[0-9]{4})?", code):
        country = country or "US"
    elif not (country and 3 <= len(code) <= 12 and re.fullmatch(r"(?=.*[0-9])[A-Z0-9]+(?:[ -][A-Z0-9]+)?", code)):
        return None
    return country, code

def _name_key(value):
    key = " ".join(re.findall(r"[a-z0-9]+", _normalized(value or "")))
    aliases = {"bangalore": "bengaluru", "bangalore urban": "bengaluru urban",
               "bombay": "mumbai", "calcutta": "kolkata", "madras": "chennai"}
    return aliases.get(key, key)

def _state_matches(value, state):
    key = _name_key(value).removeprefix("national capital territory of ")
    return bool(key and key == _name_key(state))

def _district_matches(value, district, state):
    if _name_key(state) == "delhi":
        return True
    key = _name_key(value).removesuffix(" district")
    target = _name_key(district).removesuffix(" district")
    return bool(key and (key == target or (key == "bengaluru urban" and target == "bengaluru")))

def _postal_place(row, code, country, level="locality", confirm=False):
    name = str(row["name"])[:80]
    region = ", ".join(dict.fromkeys(str(row[k]) for k in ("admin1", "country") if row.get(k)))
    return {"name": name, "lat": row["latitude"], "lon": row["longitude"],
            "area": f"{code} · {region} · approximate {level} centre",
            "timezone": row.get("timezone"), "postal_code": code, "postal_country": country,
            "requires_selection": confirm}

def _india_postal_search(code):
    if not re.fullmatch(r"[1-9][0-9]{5}", code):
        return []
    with urllib.request.urlopen("https://api.postalpincode.in/pincode/" + code, timeout=12) as response:
        payload = json.load(response)
    if not isinstance(payload, list) or not payload or payload[0].get("Status") != "Success":
        return []
    offices = [p for p in (payload[0].get("PostOffice") or [])
               if isinstance(p, dict) and str(p.get("Pincode", "")) == code and p.get("State") and p.get("District")]
    if not offices:
        return []
    # Resolve named localities in the reported state and district. A postal area
    # can contain several offices, and a district centre is only a rough fallback.
    state = offices[0]["State"]
    district = offices[0]["District"]
    names = list(dict.fromkeys(str(p.get("Name", "")).strip() for p in offices
                               if _name_key(p.get("State")) == _name_key(state)
                               and _name_key(p.get("District")) == _name_key(district)))
    names = [n for n in names if re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+){0,2}", n) and len(n) <= 35]
    names = sorted(names, key=lambda n: (-sum(_name_key(n) in _name_key(x) for x in names), len(n)))
    # Prefer a named office that matches the district, when available.
    names.sort(key=lambda n: _name_key(n) != _name_key(district))
    matches = []
    seen = set()
    def resolve(name):
        search_name = {"bengaluru": "Bengaluru", "mumbai": "Mumbai", "kolkata": "Kolkata", "chennai": "Chennai"}.get(_name_key(name), name)
        try:
            return name, _search(search_name, 10), None
        except (OSError, ValueError) as error:
            return name, [], error
    # Search a small batch of office names, checking the state and district.
    # Minor spelling differences are offered for confirmation by the user.
    with ThreadPoolExecutor(max_workers=3) as pool:
        for batch in (names[:4], names[4:8]):
            results = list(pool.map(resolve, batch))
            errors = [error for _, _, error in results if error]
            for name, rows, _ in results:
                for row in rows:
                    actual, expected = _name_key(row.get("name")), _name_key(name)
                    similarity = SequenceMatcher(None, actual, expected).ratio()
                    exact = actual == expected
                    if (row.get("country_code") != "IN" or not (exact or (len(expected) >= 8 and similarity >= .9))
                        or not _state_matches(row.get("admin1"), state)
                        or not _district_matches(row.get("admin2"), district, state)
                        or "latitude" not in row or "longitude" not in row):
                        continue
                    key = (row["latitude"], row["longitude"])
                    if key not in seen:
                        seen.add(key)
                        matches.append(_postal_place(row, code, "IN", confirm=not exact))
                    break
            if matches:
                return matches[:5]
            if results and len(errors) == len(results):
                raise errors[0]
    # Clearly label and require a selection for the district-centre fallback.
    search_name = {"bengaluru": "Bengaluru", "mumbai": "Mumbai", "kolkata": "Kolkata", "chennai": "Chennai"}.get(_name_key(district), district)
    for row in _search(search_name, 10):
        if (row.get("country_code") == "IN" and _name_key(row.get("name")) == _name_key(district)
            and _state_matches(row.get("admin1"), state) and "latitude" in row and "longitude" in row):
            return [_postal_place(row, code, "IN", "district", confirm=True)]
    return []

def _other_postal_search(country, code):
    # ZIP+4 is resolved to its five-digit ZIP area.
    lookup = code[:5] if country == "US" and re.fullmatch(r"[0-9]{5}-[0-9]{4}", code) else code
    url = "https://api.zippopotam.us/" + country + "/" + urllib.parse.quote(lookup, safe="")
    try:
        with urllib.request.urlopen(url, timeout=12) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return []
        raise
    matches = []
    for place in data.get("places", []):
        try:
            lat, lon = float(place["latitude"]), float(place["longitude"])
            name = str(place["place name"]).strip()[:80]
        except (KeyError, TypeError, ValueError):
            continue
        if not name or not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        region = ", ".join(str(v) for v in (place.get("state"), data.get("country")) if v)
        matches.append({"name": name, "lat": lat, "lon": lon,
                        "area": f"{lookup} · {region} · approximate postal centre",
                        "postal_code": lookup, "postal_country": country})
        if len(matches) == 8:
            break
    return matches

@lru_cache(maxsize=256)
def search_locations(query):
    query = query.strip()
    if len(query) < 2 or len(query) > 100:
        return []
    postal = _postal_query(query)
    if postal:
        country, code = postal
        return _india_postal_search(code) if country == "IN" else _other_postal_search(country, code)
    rows = _search(query)
    # City and district are often entered together. Search the city separately
    # when the provider cannot match the full phrase.
    parts = query.replace(",", " ").split()
    first = parts[0] if parts else ""
    if not rows and first != query and len(first) >= 3:
        rows = _search(first)
    if not rows and len(first) >= 5:
        candidates = _search(first[:3], 100)
        target = _normalized(first)
        scored = [(SequenceMatcher(None, target, _normalized(r.get("name", ""))).ratio(), r) for r in candidates]
        rows = [r for score, r in sorted(scored, key=lambda pair: pair[0], reverse=True) if score >= 0.65][:8]
    return [{"name": r["name"], "lat": r["latitude"], "lon": r["longitude"],
        "area": ", ".join(dict.fromkeys(str(r[k]) for k in ("admin1", "country") if r.get(k))),
        "timezone": r.get("timezone")} for r in rows if "latitude" in r and "longitude" in r]
