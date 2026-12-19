import io
import json
from urllib.error import HTTPError

from core import locations


def response(payload):
    return io.BytesIO(json.dumps(payload).encode())


def test_postal_inputs_and_city_names():
    assert locations._postal_query("416115") == ("IN", "416115")
    assert locations._postal_query("10001") == ("US", "10001")
    assert locations._postal_query("02139") == ("US", "02139")
    assert locations._postal_query("10001-1234") == ("US", "10001-1234")
    assert locations._postal_query("FR 75001") == ("FR", "75001")
    assert locations._postal_query("75001, FR") == ("FR", "75001")
    assert locations._postal_query("GB SW1A") == ("GB", "SW1A")
    assert locations._postal_query("New Delhi") is None
    assert locations._postal_query("Pune") is None


def test_indian_pin_resolves_only_matching_locality(monkeypatch):
    offices = [{"Pincode": "416115", "Name": "Ichalkaranji", "District": "Kolhapur", "State": "Maharashtra"}]
    monkeypatch.setattr(locations.urllib.request, "urlopen", lambda *a, **kw: response([{"Status": "Success", "PostOffice": offices}]))
    rows = [
        {"name": "Ichalkaranji", "country_code": "IN", "admin1": "Maharashtra", "admin2": "Other district", "latitude": 1, "longitude": 2},
        {"name": "Ichalkaranji", "country_code": "IN", "admin1": "Maharashtra", "admin2": "Kolhapur", "country": "India", "latitude": 16.69, "longitude": 74.46},
    ]
    monkeypatch.setattr(locations, "_search", lambda *a: rows)
    places = locations._india_postal_search("416115")
    assert len(places) == 1
    assert places[0]["name"] == "Ichalkaranji"
    assert places[0]["lat"] == 16.69
    assert places[0]["postal_code"] == "416115"
    assert not places[0]["requires_selection"]


def test_district_fallback_requires_selection(monkeypatch):
    offices = [{"Pincode": "411004", "Name": "Deccan Gymkhana", "District": "Pune", "State": "Maharashtra"}]
    monkeypatch.setattr(locations.urllib.request, "urlopen", lambda *a, **kw: response([{"Status": "Success", "PostOffice": offices}]))
    monkeypatch.setattr(locations, "_search", lambda q, *a: [] if q != "Pune" else [
        {"name": "Pune", "country_code": "IN", "admin1": "Maharashtra", "country": "India", "latitude": 18.52, "longitude": 73.85}])
    place = locations._india_postal_search("411004")[0]
    assert place["requires_selection"]
    assert "district centre" in place["area"]


def test_spelling_variant_requires_confirmation(monkeypatch):
    offices = [{"Pincode": "416101", "Name": "Jaysingpur", "District": "Kolhapur", "State": "Maharashtra"}]
    monkeypatch.setattr(locations.urllib.request, "urlopen", lambda *a, **kw: response([{"Status": "Success", "PostOffice": offices}]))
    monkeypatch.setattr(locations, "_search", lambda *a: [
        {"name": "Jaisingpur", "country_code": "IN", "admin1": "Maharashtra", "admin2": "Kolhapur", "country": "India", "latitude": 16.77, "longitude": 74.55}])
    place = locations._india_postal_search("416101")[0]
    assert place["name"] == "Jaisingpur" and place["requires_selection"]


def test_delhi_district_naming_difference(monkeypatch):
    offices = [{"Pincode": "110001", "Name": "New Delhi", "District": "Central Delhi", "State": "Delhi"}]
    monkeypatch.setattr(locations.urllib.request, "urlopen", lambda *a, **kw: response([{"Status": "Success", "PostOffice": offices}]))
    monkeypatch.setattr(locations, "_search", lambda *a: [
        {"name": "New Delhi", "country_code": "IN", "admin1": "National Capital Territory of Delhi", "admin2": "New Delhi", "country": "India", "latitude": 28.62, "longitude": 77.21}])
    assert locations._india_postal_search("110001")[0]["name"] == "New Delhi"


def test_invalid_pin_does_not_fall_back_to_city(monkeypatch):
    monkeypatch.setattr(locations.urllib.request, "urlopen", lambda *a, **kw: response([{"Status": "Error", "PostOffice": None}]))
    assert locations._india_postal_search("999999") == []
    assert locations._india_postal_search("000000") == []


def test_zip_preserves_leading_zero_and_handles_missing(monkeypatch):
    urls = []
    def fetch(url, **kwargs):
        urls.append(url)
        return response({"country": "United States", "places": [{"place name": "Cambridge", "state": "Massachusetts", "latitude": "42.36", "longitude": "-71.10"}]})
    monkeypatch.setattr(locations.urllib.request, "urlopen", fetch)
    place = locations._other_postal_search("US", "02139-1234")[0]
    assert urls == ["https://api.zippopotam.us/US/02139"]
    assert place["name"] == "Cambridge" and place["postal_code"] == "02139"
    def missing(url, **kwargs):
        raise HTTPError(url, 404, "Not found", {}, None)
    monkeypatch.setattr(locations.urllib.request, "urlopen", missing)
    assert locations._other_postal_search("US", "00000") == []


def test_city_search_still_uses_geocoder(monkeypatch):
    locations.search_locations.cache_clear()
    monkeypatch.setattr(locations, "_search", lambda *a: [{"name": "Pune", "latitude": 18.52, "longitude": 73.85, "admin1": "Maharashtra", "country": "India"}])
    assert locations.search_locations("Pune")[0]["name"] == "Pune"
    locations.search_locations.cache_clear()
