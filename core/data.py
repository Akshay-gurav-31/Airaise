"""Live provider data for the dashboard."""
import logging,os
from .live_provider import fetch_live
from .live_advice import build_live_advice
from .evaluation import record_forecasts,record_observations,metrics
from .snapshots import fetch_with_snapshots
log=logging.getLogger("caw")
def get_snapshot(hours=2,mode=None,scenario="elevated",custom_locations=None,force_refresh=False,focus_location=None,scope="all"):
    if (mode or "live").lower() != "live":
        raise ValueError("Only live data is available.")
    custom_locations=custom_locations or []
    if scope not in ("all","saved"): raise ValueError("Unknown comparison scope.")
    selected=[focus_location] if focus_location else custom_locations
    live=fetch_with_snapshots(selected,force=force_refresh)
    for e in live["errors"]: log.warning("provider error: %s",e)
    # User supplied places stay in the current view and do not mix with the shared venue ledger.
    names={g["ground"] for g in live["grounds"] if not g.get("custom")}
    if not os.getenv("TABLE"):
        record_forecasts([g for g in live["grounds"] if g["ground"] in names])
        record_observations([r for r in live["observations"] if r.get("ground") in names])
    a=build_live_advice(live,hours)
    a["evaluation"]=metrics() if not os.getenv("TABLE") else {"status":"pending"}
    a["provider_issues"]=len(live["errors"]); return a
