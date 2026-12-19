# Airaise AWS deployment

This project already has a complete AWS backend in `template.yaml`. The
lowest-complexity deployment keeps that backend and uses Amplify Hosting only
for the static dashboard. Do not add an Amplify Gen 3 `backend` block: that
would introduce a second backend (Postgres/auth/data API) and would duplicate
the working SAM Lambda and DynamoDB design.

## Architecture

```text
Amplify Hosting (static dashboard + CDN)
                 |
                 v
        API Gateway HTTP API
                 |
                 v
       ApiFn Lambda (Python 3.12)
          |                  |
          v                  v
   DynamoDB snapshots   live provider fallback

EventBridge rate(30 minutes) -> IngestFn Lambda -> DynamoDB
```

`IngestFn` stores the latest snapshots, forecast history, station observations
and validation metrics. `ApiFn` reads recent snapshots and falls back to live
providers when a snapshot is unavailable or older than 90 minutes. The
frontend receives only `AdviceUrl` through the `CAW_API_BASE` environment
variable; provider credentials stay in SAM parameters or a secret-management
workflow and are never committed to Git.

## Cost guardrails (before deployment)

This is an estimate, not a bill guarantee. It assumes one small development
stack, PAY_PER_REQUEST DynamoDB, one EventBridge schedule, low dashboard
traffic, no NAT Gateway, no provisioned Lambda concurrency and no paid
monitoring. Region, account age, free-tier status, data transfer and provider
usage can change the result.

| Service | Expected development usage | Cost expectation |
| --- | --- | --- |
| Amplify Hosting | One static app on the Basic plan | $0 within the current Basic allowances; overages are disabled by default |
| Lambda | API requests plus one scheduled ingestion every 30 minutes | Usually $0 within 1M requests and 400,000 GB-seconds/month |
| API Gateway HTTP API | Low request volume | Usually $0 for an eligible account within 1M HTTP API calls/month; then usage pricing applies |
| DynamoDB | One PAY_PER_REQUEST table, small history | Usually $0 at this scale and within the documented free allowance |
| EventBridge | One existing `AWS::Events::Rule` schedule, about 1,440 invocations/month | No custom event bus is needed; the schedule is expected to be negligible at this volume, but verify the current rule/Scheduler price for the selected region |
| S3/CloudFront delivery | Managed by Amplify Hosting | Included in the Amplify plan allowances for this small app |

For a conservative budget, set an AWS Billing Budget and an alert before
creating the stack. No resource is created by this repository change.

Official pricing references:

* [Amplify pricing](https://aws.amazon.com/amplify/pricing/)
* [Lambda pricing](https://aws.amazon.com/lambda/pricing/)
* [API Gateway pricing](https://aws.amazon.com/api-gateway/pricing/)
* [DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/)
* [EventBridge pricing](https://aws.amazon.com/eventbridge/pricing/)

## Prerequisites

Install locally before deployment:

1. AWS CLI v2 and AWS SAM CLI.
2. Docker Desktop running for `sam build --use-container`.
3. Node.js 24 or newer for the current Amplify agent workflow. The build
   script itself uses only Node built-ins and has no npm dependency install.
4. An AWS identity with permission to deploy the SAM stack and create/manage
   the Amplify Hosting app. Do not paste credentials into this repository.

Verify the tools and identity:

```powershell
aws --version
sam --version
node --version
aws sts get-caller-identity
```

The current workstation did not have AWS CLI or SAM CLI available during the
repository review, so deployment cannot be safely executed until those tools
are installed and an AWS login is configured.

## 1. Deploy the existing SAM backend

Run from the repository root. The guided deploy prompts for parameters without
writing their secret values to tracked files.

```powershell
sam validate --lint
sam build --use-container
sam deploy --guided
```

Use a stack name such as `airaise`, keep `CAPABILITY_IAM`, and provide:

* `OpenAQApiKey`: provider key, entered interactively or through a secure CI
  secret. Leave blank if station data is not needed.
* `OpenWeatherMapApiKey`: provider key, entered interactively or through a
  secure CI secret. Leave blank if OpenWeather data is not needed.
* `MonitoredLocations`: JSON array of the locations to ingest.
* `WebOrigin`: use `*` only for a short bootstrap. Replace it with the exact
  Amplify HTTPS origin before sharing the app publicly.

Do not commit `.env`, `samconfig.toml` containing secrets, generated
`.aws-sam/` files, or provider keys. After deployment, capture the stack
output named `AdviceUrl`:

```powershell
aws cloudformation describe-stacks --stack-name airaise `
  --query "Stacks[0].Outputs[?OutputKey=='AdviceUrl'].OutputValue" `
  --output text
```

## 2. Configure Amplify Hosting

`amplify.jsonc` is committed intentionally. It has no backend block and no
secret. Its build command runs the existing `scripts/build-frontend.mjs` and
publishes `amplify-dist`.

The AWS Amplify agent workflow documented by AWS is:

```powershell
aws amplifygen3 help
aws amplifygen3 create --name airaise
aws amplifygen3 var set CAW_API_BASE "https://<api-id>.execute-api.<region>.amazonaws.com/advice"
aws amplifygen3 deploy
```

The first `deploy` is a preview deployment. Set the variable separately for
each environment that you use. If your installed CLI exposes environment
flags, select the preview or production environment explicitly; otherwise use
the Amplify console's environment variables screen. Never place the API URL
or provider keys in `amplify.jsonc`.

After the preview URL is known, redeploy SAM with `WebOrigin` set to that exact
HTTPS origin. Then refresh the Amplify variable if the backend output changed.
This two-step bootstrap avoids a wildcard CORS setting in the final hosted
app.

Do not run a production deploy, delete an Amplify app, delete the SAM stack,
or disable access control without a separate confirmation.

## 3. Verification

Run the local regression suite before touching AWS:

```powershell
& .\\.venv\\Scripts\\python.exe -B -m pytest -q -p no:cacheprovider
```

After a preview backend is approved, check the read-only health and API paths:

```powershell
curl.exe -i "https://<api-id>.execute-api.<region>.amazonaws.com/health"
curl.exe -i "https://<api-id>.execute-api.<region>.amazonaws.com/advice?hours=2&mode=live&scope=all"
curl.exe -i "https://<api-id>.execute-api.<region>.amazonaws.com/locations/search?q=Ichalkaranji"
```

Confirm that the health response is successful, the advice response contains
live/provider status rather than simulated data, and the location endpoint
returns suggestions. The EventBridge rule runs every 30 minutes; inspect its
target and Lambda logs in the AWS console after the first approved run.

## Cleanup (manual and destructive)

Only run these after confirming the exact stack and app names. They delete AWS
resources and are intentionally not run by this setup:

```powershell
sam delete --stack-name airaise
aws amplifygen3 app delete --app airaise --yes
```
