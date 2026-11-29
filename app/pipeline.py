"""LangChain + Groq pipeline that turns logs/metrics/code into a structured JSON report."""

import os

from langchain_core.prompts import PromptTemplate

# NOTE: llama-3.3-70b-versatile (used by the original project) was shut down by Groq on 2026-08-16.
# openai/gpt-oss-120b is Groq's recommended replacement. See https://console.groq.com/docs/models
GROQ_MODEL = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"

PROMPT = """You are an expert Site Reliability Engineer. Analyse the anomalous logs and system metrics
of the web service "{service}" and produce a root cause analysis.

## Anomalous log lines (ERROR / WARNING)
{logs}

## Latest metrics of the service
- CPU Usage (%): {cpu_usage}
- Memory Usage (%): {memory_usage}
- Response Time (s): {response_time}
- Error Rate (% of requests failing): {error_rate}
- DB Query Time (s): {db_query_time}
- Throughput (requests/s): {throughput}

## Source code of the service (may be truncated)
```python
{code_context}
```

Tasks:
1. Identify the anomaly / performance degradation and its most likely root cause. Use the source code
   to point at the exact endpoint or function responsible when possible.
2. Judge the severity: "Low", "Medium" or "High".
3. Recommend concrete, actionable fixes.
If the problem is caused by an external dependency (database, cache, third-party API) say so clearly.

Respond with ONLY a valid JSON object (no markdown, no extra text) using exactly these keys:
{{
  "Root Cause": "one or two sentences",
  "Severity Level": "Low | Medium | High",
  "Affected Services": ["..."],
  "Metrics Analysis": {{
    "CPU Usage": <number or null>,
    "Memory Usage": <number or null>,
    "Response Time": <number or null>,
    "Error Rate": <number or null>,
    "DB Query Time": <number or null>,
    "Throughput": <number or null>
  }},
  "Log Analysis": [
    {{"Timestamp": "...", "Log Level": "ERROR | WARNING", "Message": "..."}}
  ],
  "Performance Comparison": {{"<metric>": "how it deviates from normal"}},
  "Recommended Solution": ["..."],
  "Next Steps": ["..."]
}}
"""

TEMPLATE = PromptTemplate(
    input_variables=[
        "service", "logs", "cpu_usage", "memory_usage", "response_time",
        "error_rate", "db_query_time", "throughput", "code_context",
    ],
    template=PROMPT,
)


def api_key_configured() -> bool:
    key = (os.getenv("GROQ_API_KEY") or "").strip()
    return bool(key) and not key.lower().startswith("your")


class AnalysisChain:
    """Prompt -> Groq. Uses JSON mode; if the chosen model rejects JSON mode, retries without it."""

    def __init__(self, llm):
        self.json_chain = TEMPLATE | llm.bind(response_format={"type": "json_object"})
        self.plain_chain = TEMPLATE | llm
        self.json_mode = True

    def invoke(self, inputs: dict):
        if self.json_mode:
            try:
                return self.json_chain.invoke(inputs)
            except Exception as exc:
                text = str(exc).lower()
                if "response_format" in text or "json mode" in text or "json_object" in text:
                    self.json_mode = False  # model does not support JSON mode -> plain prompting
                else:
                    raise
        return self.plain_chain.invoke(inputs)


def init_pipeline():
    """Return an AnalysisChain, or None when no Groq key is configured."""
    if not api_key_configured():
        return None

    from langchain_groq import ChatGroq

    kwargs = {
        "model": GROQ_MODEL,
        "temperature": 0.2,
        "api_key": os.getenv("GROQ_API_KEY").strip(),
        "max_retries": 1,
        "timeout": 45,
    }
    if "gpt-oss" in GROQ_MODEL:
        kwargs["reasoning_effort"] = "low"  # faster, fewer tokens; plenty for log analysis
    if os.getenv("GROQ_BASE_URL"):  # only used for testing against a mock server
        kwargs["base_url"] = os.getenv("GROQ_BASE_URL")

    return AnalysisChain(ChatGroq(**kwargs))
