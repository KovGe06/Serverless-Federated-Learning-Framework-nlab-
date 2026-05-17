"""CloudEvent sending for SFL Framework.

Knative sets K_SINK automatically on every service.
No other configuration needed.
"""
import os
import time
import requests

try:
    from cloudevents.http import CloudEvent
    from cloudevents.conversion import to_structured
except ImportError:
    from cloudevents.v1.http import CloudEvent, to_structured


def send_event(event_type: str, source: str, data: dict, **extensions) -> None:
    url = os.environ.get("K_SINK") or os.environ.get("BROKER_URL", "")
    event = CloudEvent(
        {"type": event_type, "source": source,
         "datacontenttype": "application/json", **extensions},
        data,
    )
    headers, body = to_structured(event)
    requests.post(url, data=body, headers=headers)
    print(f"[EVENT] {event_type}", flush=True)


def send_event_with_retry(event_type: str, source: str, data: dict,
                          retries: int = 20, retry_delay: float = 5.0,
                          **extensions) -> None:
    """Used by the gateway for cold-start tolerance."""
    for attempt in range(retries):
        try:
            send_event(event_type, source, data, **extensions)
            return
        except Exception as exc:
            print(f"[EVENT RETRY {attempt + 1}/{retries}] {exc}", flush=True)
            time.sleep(retry_delay)
