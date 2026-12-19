# Airaise Advanced Build

Version: 2.0.0

This package includes the UI/UX and backend hardening upgrade over the supplied v3 archive.

Highlights:
- Searchable dashboard with location filters and saved practice grounds.
- Operational KPI strip and explicit site-verification status.
- Improved station evidence provenance and simulated-data labelling.
- Collision-resistant DynamoDB station-observation keys.
- Consistent local/AWS validation: one-to-one matching, 30-minute tolerance, 25 km station radius, and 30-pair minimum.
- API duration validation, generic error responses, API Gateway CORS configuration and throttling.

Verification performed in this environment:
- `python -m pytest -q tests`: passed.
- `python -m compileall -q core handlers local_server.py`: passed.
- Frontend inline JavaScript syntax check with Node.js: passed.

Not verified here:
- An actual AWS deployment and live Open-Meteo/OpenAQ connectivity.
- Exact practice-ground coordinates; these remain approximate and unverified until confirmed by the project owner.
