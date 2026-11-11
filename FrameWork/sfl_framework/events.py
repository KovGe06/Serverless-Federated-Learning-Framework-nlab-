import os
import requests
from cloudevents.v1.http import CloudEvent
from cloudevents.v1.conversion import to_structured


def send_event(event_type: str, source: str, data: dict, **extensions) -> None:
    url = os.environ.get("K_SINK") or os.environ.get("BROKER_URL")
    attributes = {"type": event_type, "source": source, "datacontenttype": "application/json"}
    attributes.update(extensions)
    headers, body = to_structured(CloudEvent(attributes, data))
    response = requests.post(url, data=body, headers=headers)
    response.raise_for_status()
    print(f"[EVENT] {event_type}", flush=True)
