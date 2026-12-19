# Airaise

<p align="center">
  <img src="web/logo.png" alt="Airaise logo" width="420">
</p>

<p align="center"><strong>Live air-quality decision support for outdoor practice planning.</strong></p>

Airaise helps a campus sports team compare practice grounds and future start times during poor winter air quality. It combines Open-Meteo forecast guidance with clearly separated OpenAQ station evidence and optional OpenWeather context. The application is live-data only. It never turns missing data into a clean-air result and it is not medical advice or medical clearance.

## Dashboard preview

![Airaise dashboard preview](docs/dashboard-preview.png)

## What the project solves

Air-quality decisions are difficult when forecasts are modelled at a grid point but physical stations are sparse, distant, stale, or reporting at different times. Airaise keeps those signals separate and makes their limitations visible:

- Forecast windows rank available practice options by modelled PM2.5.
- Station observations show source, station identity, distance, pollutant, value, and report age.
- Locations can be entered as a city, Indian PIN, US ZIP, country-qualified postal code, device location, map point, or exact coordinates.
- Saved locations can be reviewed individually or compared together.
- Unavailable data is shown explicitly instead of being replaced with simulated values.

## Key features

- Live Open-Meteo hourly PM2.5 forecasts.
- Optional OpenAQ station observations and OpenWeather weather and air-pollution context.
- Practice durations of one, two, or three hours.
- Daylight screening from 06:00 to 18:00 local time.
- Search, GPS location, map selection, saved places, and saved-place comparison.
- Responsive three-panel dashboard with independently scrollable content areas.
- Station freshness labels, distance labels, provider status, and location verification notes.
- AWS ingestion, DynamoDB history, scheduled validation, API Gateway throttling, and configurable CORS.

## Decision model

The decision engine is deterministic. For a duration of `d` hours, a valid window requires `d + 1` consecutive hourly forecast points. Gaps break a window. Every ground and start-time pair is ranked together by its forecast mean. OpenAQ observations inform evidence and validation, but they do not alter the forecast ranking.

The API returns one of these outcomes:

- `LOWEST_FORECAST_WINDOW`: at least one valid future window is available.
- `NO_WINDOW_BELOW_SCREENING`: valid windows exist, but all exceed the project screening level.
- `NO_DATA`: a valid forecast window is unavailable.

The 60 micrograms per cubic metre value is a project screening rule. It is not a health threshold or a safety guarantee.

## Data and providers

| Provider | Purpose | Required |
| --- | --- | --- |
| Open-Meteo | Hourly forecast model and geocoding | Yes for live forecasts |
| OpenAQ | Nearby measured PM2.5 station observations | Optional API key |
| OpenWeather | Current weather, air pollution, hourly pollution forecast, reverse city lookup, and map tiles | Optional API key |
| OpenStreetMap and CARTO | Interactive map tiles | No account in the application |
| India Postal PIN API and Zippopotam.us | Postal-code lookup | No account in the application |

Provider responses are labelled in the dashboard. Station observations older than three hours remain visible but are labelled as stale. Stations farther than five kilometres are labelled distant, and stations beyond 25 kilometres are excluded from station comparison and validation.

## Architecture

```text
Browser
  |
  +-- Local server, or Amplify static hosting
  |
  +-- API Gateway HTTP API
        |
        +-- ApiFn Lambda --> DynamoDB snapshots and history
        |                 \-> live provider fallback
        |
        +-- EventBridge every 30 minutes --> IngestFn Lambda --> DynamoDB
```

The production backend is defined in [`template.yaml`](template.yaml). Amplify Hosting is used only for the static frontend. The existing SAM backend remains responsible for Lambda, API Gateway, DynamoDB, and EventBridge.

## Technology stack

- Python 3.12 for Lambda and the local server.
- Vanilla HTML, CSS, and JavaScript for the frontend.
- AWS SAM, Lambda, API Gateway HTTP API, DynamoDB, and EventBridge.
- Amplify Hosting for the static frontend build.
- Leaflet for the interactive map.
- Open-Meteo, OpenAQ, OpenWeather, OpenStreetMap, CARTO, India Postal PIN API, and Zippopotam.us.
- Pytest for automated tests.

## Repository layout

```text
core/                 Decision engine, providers, locations, scoring, and evidence
handlers/             Lambda handlers for the API and scheduled ingestion
scripts/              Frontend build and live-provider diagnostic tools
tests/                Regression and behavior tests
web/                  Frontend HTML, icons, logo, poster, and background video
template.yaml         AWS SAM infrastructure definition
amplify.jsonc         Amplify static-hosting build configuration
amplify.yml           Amplify build settings compatibility file
docs/aws-deployment.md
                      Reproducible AWS deployment and verification guide
```

## Local installation

Requirements:

- Python 3.12 or newer.
- Node.js for the frontend build script.
- Internet access for live provider calls.

Create an environment and install the runtime and test dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create a local `.env` file when provider keys are needed. Never commit it:

```dotenv
OPENAQ_API_KEY=
OPENWEATHERMAP_API_KEY=
CAW_EVAL_DB=data/evaluation.sqlite3
```

Open-Meteo forecast functionality does not require a key. OpenAQ station evidence and OpenWeather features require their respective keys.

## Run locally

Start the live local server from the repository root:

```powershell
python local_server.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The local server exposes the same live-only behavior used by the dashboard and serves the background assets with byte-range support.

To inspect a live provider response for a ground:

```powershell
python scripts/check-live.py --ground "IIT Patna (Bihta)"
```

The diagnostic prints forecast availability, station distances, provider status, and report times. It exits with status `2` when no forecast is available.

## Test and verification

Run the complete test suite:

```powershell
python -m pytest -q tests
```

The tests cover scoring, forecast windows, postal lookup behavior, device location, station comparison, evaluation matching, scheduled ingestion, local HTTP behavior, hosting configuration, and dashboard panel layout. `core/data_demo.py` remains only as a labelled test fixture; the live application does not use it.

## AWS and Amplify deployment

The reproducible deployment guide is [`docs/aws-deployment.md`](docs/aws-deployment.md). The short workflow is:

```powershell
sam validate --lint
sam build --use-container
sam deploy --guided
```

After the SAM stack is deployed, set the Amplify build variable `CAW_API_BASE` to the stack `AdviceUrl` ending in `/advice`. The frontend build is:

```powershell
$env:CAW_API_BASE = "https://<api-id>.execute-api.<region>.amazonaws.com/advice"
node scripts/build-frontend.mjs
```

The build publishes only the frontend HTML, generated API configuration, logo and icon assets, poster, and optimized background video. Provider keys and AWS credentials must remain outside the repository.

## Production considerations

- Replace the SAM `WebOrigin` wildcard with the exact hosted dashboard origin.
- Keep provider credentials in deployment parameters or a managed secret workflow.
- Add authentication, monitoring, alarms, and a WAF before exposing a public production API.
- Review every practice-ground coordinate. Coordinates shipped in `core/grounds.py` are approximate and unverified.
- Review official local air-quality guidance before outdoor activity. Airaise is decision support, not a medical or emergency service.

## Documentation

- [AWS deployment guide](docs/aws-deployment.md)
- [SAM template](template.yaml)
- [Frontend build script](scripts/build-frontend.mjs)
- [Version notes](VERSION.md)
