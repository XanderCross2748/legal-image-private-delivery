from __future__ import annotations

import json
import os

import httpx


payload = {
    "matter_id": "MAT-2026-1042",
    "client_name": "Jordan Lee",
    "document_title": "Signed settlement agreement",
    "signed_on": "2026-09-13",
    "deadline": "2026-09-18",
    "visual_brief": "A signed agreement on a tidy desk with a subtle courthouse motif",
    "link_expires_seconds": 900,
}

response = httpx.request(
    method="POST",
    url=os.environ.get("SERVICE_URL", "http://127.0.0.1:8000/matters/deliver"),
    json=payload,
    timeout=90.0,
)
response.raise_for_status()
print(json.dumps(response.json(), indent=2))
