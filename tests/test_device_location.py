import json
from pathlib import Path

from core import data, locations
from handlers import api


def test_reverse_returns_nearest_city_without_changing_device_coordinates(monkeypatch):
    monkeypatch.setenv("OPENWEATHERMAP_API_KEY", "test")
    monkeypatch.setattr(locations, "_reverse_weather", lambda *args: [
        {"name": "Kolhapur", "lat": 16.70, "lon": 74.24, "state": "Maharashtra", "country": "IN"},
        {"name": "Ichalkaranji", "lat": 16.69, "lon": 74.46, "state": "Maharashtra", "country": "IN"}])
    result = locations.reverse_location(16.69, 74.46)
    assert result == {"name": "Ichalkaranji", "area": "Maharashtra, IN", "nearby": False}
    selected = locations.validate_locations([{**result, "lat": 16.6901, "lon": 74.4601, "device": True}])[0]
    assert selected["lat"] == 16.6901 and selected["lon"] == 74.4601
    assert selected["coord_status"] == "device estimate"


def test_reverse_lookup_errors_and_distant_cities(monkeypatch):
    monkeypatch.setenv("OPENWEATHERMAP_API_KEY", "test")
    monkeypatch.setattr(locations, "_reverse_weather", lambda *args: [{"name": "Pune", "lat": 18.52, "lon": 73.85}])
    assert locations.reverse_location_response(16.69, 74.46)[0] == 404
    assert locations.reverse_location_response("nan", 74)[0] == 400
    monkeypatch.delenv("OPENWEATHERMAP_API_KEY")
    assert locations.reverse_location_response(16.69, 74.46)[0] == 503


def test_reverse_hosted_route(monkeypatch):
    monkeypatch.setattr(locations, "reverse_location", lambda *args: {"name": "Ichalkaranji", "area": "Maharashtra, IN", "nearby": False})
    response = api.handler({"rawPath": "/locations/reverse", "queryStringParameters": {"lat": "16.69", "lon": "74.46"}}, None)
    assert response["statusCode"] == 200
    assert json.loads(response["body"])["location"]["name"] == "Ichalkaranji"


def test_no_implicit_patna_when_loading_locations(monkeypatch):
    selected = [{"name": "Ichalkaranji", "lat": 16.69, "lon": 74.46}]
    calls = []
    def fetch(grounds, force=False):
        calls.extend(grounds)
        return {"grounds": [], "observations": [], "errors": [], "data_mode": "LIVE", "providers": [], "disclaimer": ""}
    monkeypatch.setattr(data, "fetch_with_snapshots", fetch)
    monkeypatch.setattr(data, "record_forecasts", lambda *args: None)
    monkeypatch.setattr(data, "record_observations", lambda *args: None)
    monkeypatch.setattr(data, "metrics", lambda: {})
    monkeypatch.delenv("TABLE", raising=False)
    data.get_snapshot(custom_locations=selected)
    assert calls == selected


def test_scheduled_locations_are_explicit_and_city_independent(monkeypatch):
    monkeypatch.delenv("CAW_MONITORED_LOCATIONS", raising=False)
    assert locations.monitored_locations() == []
    monkeypatch.setenv("CAW_MONITORED_LOCATIONS", json.dumps([{"name": "Ichalkaranji", "lat": 16.69, "lon": 74.46}]))
    assert locations.monitored_locations()[0]["name"] == "Ichalkaranji"


def test_dashboard_has_neutral_locations_and_logo():
    page = (Path(__file__).resolve().parents[1] / "web" / "index.html").read_text(encoding="utf-8")
    assert "Compare Patna" not in page and "Show all Patna" not in page
    assert 'src="logo-mark.png"' in page and 'href="favicon.ico"' in page
    assert "navigator.geolocation.getCurrentPosition" in page and "locations/reverse" in page
