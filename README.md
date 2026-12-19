# Airaise

Decision support for choosing a **practice ground and start time** during winter smog. It is not a medical
safety tool: the 60 µg/m³ level is a project screening rule, not clearance.

## Product experience
- Responsive operations-style dashboard with location search, forecast-availability filters, live refresh, map view, KPI strip, ranked ground/time comparison, station freshness and explicit location-verification status.
- Saved UI state is not required for a decision; filters never alter the underlying forecast calculations.
- The dashboard uses live providers only. If a forecast is unavailable, it shows an unavailable message.
- The ground comparison shows each returned station's PM2.5, distance and exact last report time in the ground's time zone. Readings older than three hours remain visible and are labelled. A station within 5 km is marked nearby. Readings from 5 to 25 km are marked distant.
- Search for a ground and choose **Save this ground**. After saving two or more, choose **Compare saved grounds**. Use **Places** to enter exact coordinates or pick a point on the map.

## Backend and evidence controls
- AWS ingestion stores station identity, ground, distance, coordinates, pollutant, source and observation timestamp. The sort key includes station identity plus timestamp to prevent concurrent stations overwriting each other.
- AWS and local validation use a 30-minute matching tolerance, a 25 km maximum station distance, one-to-one nearest-time matching, matured forecasts only, and a 30-pair minimum before MAE/RMSE/bias are exposed.
- Unknown station distance is not treated as zero distance. Unattributed readings are excluded from validation.
- API rejects unsupported practice durations, uses generic client errors and logs technical details server-side. API Gateway throttling and configurable CORS origin are included in the SAM template.

## How it decides
- **Forecast ranks, stations inform.** Open-Meteo hourly PM2.5 (gridded model) ranks options. OpenAQ station
  measurements are shown separately (name, distance, pollutant, value, time, age), flag stale or disagreeing data,
  and feed validation. They do not alter the ranking.
- **Correct windows.** A d-hour window needs d+1 consecutive hourly points (2 h = 3 points, mean of the three);
  gaps break the window. Only windows starting after "now" within 06:00–18:00 IST are considered.
- **Ground × time ranking.** Every (ground, start time) pair is ranked together by forecast mean.
- **Neutral outcomes:** `LOWEST_FORECAST_WINDOW`, `NO_WINDOW_BELOW_SCREENING`, `NO_DATA`. Missing data is never
  treated as clean air. The language model (optional Strands agent) only explains the result; it predicts nothing.
- **Validation:** forecasts (future targets only) are stored with ground, station, distance and timestamps; error
  metrics appear only after ≥30 matched pairs, with station count and date range. Otherwise "insufficient data".

## Add your own location

Use the search box at the top of the dashboard to enter a city or postal code, for example `Pune`, `416115` or `10001`. A six-digit code is treated as an Indian PIN and a five-digit code as a US ZIP. For other countries, include the two-letter country code, for example `FR 75001`. Postal coverage depends on the provider. Select a suggestion when a PIN covers multiple localities or only a district centre can be found. Postal coordinates are approximate.

Choose **Enter coordinates** to save a name and coordinates or pick a point on the map. Up to five locations are saved in the current browser. Adding one selects it in the forecast chart when data is available. Open the same dialog to remove a saved location.

Indian PIN records come from the community-run [India Postal PIN Code API](https://api.postalpincode.in/pincode/110001) and are matched to [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api). Other postal lookups use [Zippopotam.us](https://docs.zippopotam.us/). A US ZIP+4 is resolved to its five-digit area.

Live forecasts use Open-Meteo model estimates. OpenAQ station observations appear separately when a configured key and nearby coverage are available. Location coordinates are sent to the live providers to retrieve data. Results are reused for up to five minutes, while **Refresh data** requests a fresh update.

Set `OPENWEATHERMAP_API_KEY` in `.env` to show OpenWeather current weather, current air estimates and the hourly pollution forecast alongside the Open-Meteo outlook. OpenWeather values are labelled separately and do not change the Open-Meteo window ranking. An unrecognized key or unavailable provider is reported in the dashboard. The SAM template accepts `OpenWeatherMapApiKey` at deployment.

## Run
    pip install -r requirements.txt
    python -m pytest -q tests
    python local_server.py             # http://127.0.0.1:8000
Live data needs internet. Set `OPENAQ_API_KEY` for station data. Older readings remain visible with their report times and age.

To check an actual provider response for a campus, run `python scripts/check-live.py --ground "IIT Patna (Bihta)"`. The check prints the forecast status, station distances and report times. It exits with code 2 when no forecast is available.

## AWS and Amplify Hosting

1. Build and deploy the backend using AWS SAM. On Windows, run `sam build --use-container` with Docker running, followed by `sam deploy --guided` from the project root. Set the OpenAQ and OpenWeather parameters if you have those provider keys.
2. Copy the `AdviceUrl` output from the deployed stack. In Amplify Hosting, connect this repository and set the build environment variable `CAW_API_BASE` to that full HTTPS URL, ending in `/advice`.
3. Amplify uses `amplify.yml` to build the public frontend in `amplify-dist`. The build stops if the API URL is missing. Only the HTML, configuration, poster and optimized background video are published.
4. The EventBridge schedule invokes the ingestion Lambda every 30 minutes. DynamoDB holds the latest ground snapshots and the forecast and station history. The API uses recent snapshots and falls back to live providers when a snapshot is unavailable or older than 90 minutes. Refresh requests live data.
5. The scheduled job stores validation metrics for the last seven days. At least 30 unique matched observations are required before error figures appear. The first scheduled run can take up to 30 minutes after deployment.

For a manual Amplify deployment, set `CAW_API_BASE` in your shell, run `node scripts/build-frontend.mjs`, and zip the **contents** of `amplify-dist` for upload. AWS documents [build settings](https://docs.aws.amazon.com/amplify/latest/hosting/userguide/build-settings.html) and [manual deployments](https://docs.aws.amazon.com/amplify/latest/hosting/userguide/manual-deploys.html).

For the reproducible AWS CLI/SAM/Amplify agent workflow, architecture, cost
guardrails and verification commands, see [`docs/aws-deployment.md`](docs/aws-deployment.md).

Station lookup returns readings from up to eight of the nearest PM2.5 locations within 25 km. Older reports and incomplete lookups are labelled. The 5 km and three-hour labels are project comparison rules and do not establish local conditions or medical clearance.

## Known limits
- **Ground coordinates are not surveyed.** `core/grounds.py` marks each as approximate/unverified; confirm every
  one on the map link. The earlier "NIT Patna Sports Ground" point (Bihta) was wrong; NIT Patna's main campus is on
  Ashok Rajpath, and IIT Patna is at Bihta. Both are now separate, approximate entries.
- Station coverage varies. Check the live provider response for each ground and review report times.
- Accuracy requires sufficient matched historical observations. The dashboard reports insufficient data until the minimum is met.
- Exact practice-ground coordinates remain unverified/approximate. Do not describe a result as a verified venue recommendation until each exact practice area is confirmed and marked `verified` in `core/grounds.py`.
- `WebOrigin` defaults to `*` for first-run convenience. Set it to the exact HTTPS dashboard origin before hosting; CORS is not authentication. Add an authorizer, WAF, alarms and production monitoring before public production use.
- SAM CLI is required to validate and deploy the template. Never commit `.env`; rotate any key that was shared.

## Upgrade notes — Advanced build
- Added ground search, forecast/verified/saved filters, persistent saved-ground favourites, operational KPI strip, improved responsive layouts, keyboard focus styles and reduced-motion support.
- Added explicit provisional-location status to rankings and dashboard; unverified coordinates are never described as verified venues.
- Physical station evidence includes sensor identity and observation timestamps.
- Harmonised local and AWS validation rules and added regression tests for duplicate observation matching and missing-distance exclusion.
