# Airaise — Advanced Build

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
- `python -m pytest -q`: 19 passed.
- `python -m compileall -q core handlers agent local_server.py`: passed.
- Frontend inline JavaScript syntax check with Node.js: passed.

Not verified here:
- `sam validate --lint` and an actual AWS deployment (SAM CLI is not installed in this environment).
- Live Open-Meteo/OpenAQ connectivity and real station coverage.
- Exact practice-ground coordinates; these remain approximate/unverified until confirmed by the project owner.
