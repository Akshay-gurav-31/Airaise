"""Optional Strands Agents interface for natural-language explanation.

Core recommendations are deterministic and remain available without an LLM.
This agent explains the structured output; it must not override decision thresholds.
Requires `pip install -r requirements-agent.txt` and AWS Bedrock credentials/permissions.
"""
import json
from strands import Agent,tool
from core.data import get_snapshot

@tool
def get_clear_air_evidence()->dict:
    """Fetch current ground rankings, modelled PM2.5 forecasts, weather context and provenance."""
    data=get_snapshot()
    # Keep the tool payload focused and preserve provider labels/disclaimers.
    return {"decision":data["decision"],"headline":data["headline"],
      "summary":data["summary"],"pick":data.get("pick"),
      "grounds":data["grounds"],"providers":data["providers"],
      "data_mode":data["data_mode"],"disclaimer":data["disclaimer"]}

agent=Agent(
 tools=[get_clear_air_evidence],
 system_prompt=(
  "You are Clear Air Window's evidence explainer. Call get_clear_air_evidence before answering. "
  "Never invent readings, station coverage, confidence scores, or health guarantees. "
  "Explicitly distinguish Open-Meteo gridded model forecasts from OpenAQ physical station observations. "
  "Explain the chosen window using only returned PM2.5 and weather context. "
  "If no recommended window exists, say so and suggest indoor practice or checking again later. "
  "Do not provide medical advice or override the deterministic decision."
 )
)
if __name__=="__main__":
    print(agent("Explain the best-supported practice option and its evidence limitations."))
