from __future__ import annotations

import base64
import hashlib
import time
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable
from urllib.parse import quote

BASE_URL = "https://api.infrai.cc/v1"


class InfraiError(Exception):
    def __init__(self, code: str, detail: dict[str, Any], status_code: int) -> None:
        super().__init__(detail.get("message") or code)
        self.code = code
        self.detail = detail
        self.status_code = status_code


class InfraiStorage:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = BASE_URL,
        transport: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        import httpx

        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
            timeout=30.0,
        )
        self._sleep = sleep

    def _request(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        for attempt in range(4):
            response = self._client.request(method=method, url=path, json=body)
            try:
                envelope = response.json()
            except ValueError:
                response.raise_for_status()
                raise RuntimeError("Infrai returned a non-JSON response")

            if response.status_code == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 2**attempt
                self._sleep(delay)
                continue

            if not envelope.get("ok"):
                detail = envelope.get("error") or {"message": "Request rejected"}
                raise InfraiError(
                    str(detail.get("code", "INFRAI_REQUEST_REJECTED")),
                    detail,
                    response.status_code,
                )
            response.raise_for_status()
            return envelope.get("data") or {}
        raise RuntimeError("Retry loop ended unexpectedly")

    def create_bucket(self, bucket: str) -> None:
        self._request(
            "POST",
            "/storage/bucket/create",
            {
                "name": bucket,
                "idempotency_key": f"bucket-{bucket}",
            },
        )

    def put_png(self, bucket: str, key: str, image_base64: str, request_id: str) -> None:
        path = f"/storage/object/put/{quote(bucket, safe='')}/{quote(key, safe='')}"
        self._request(
            "PUT",
            path,
            {
                "data_base64": image_base64,
                "content_type": "image/png",
                "idempotency_key": f"put-{request_id}",
            },
        )

    def presign_download(self, bucket: str, key: str, expires_seconds: int) -> str:
        path = f"/storage/object/presign/{quote(bucket, safe='')}/{quote(key, safe='')}"
        data = self._request(
            "POST",
            path,
            {
                "op": "get",
                "expires_seconds": expires_seconds,
                "response_disposition": "inline",
            },
        )
        return str(data["url"])


class InfraiImageGenerator:
    def __init__(self, api_key: str) -> None:
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key,
            base_url="https://api.infrai.cc/v1",
            max_retries=3,
        )

    def generate_png(self, prompt: str) -> str:
        result = self._client.images.generate(
            model="auto",
            prompt=prompt,
            response_format="b64_json",
        )
        encoded = result.data[0].b64_json
        if not encoded:
            raise RuntimeError("Image response did not contain PNG data")
        base64.b64decode(encoded, validate=True)
        return encoded


@dataclass(frozen=True)
class MatterIntake:
    matter_id: str
    client_name: str
    document_title: str
    signed_on: date
    deadline: date
    visual_brief: str


@dataclass(frozen=True)
class DeliveryReceipt:
    matter_id: str
    object_key: str
    download_url: str
    expires_seconds: int
    follow_up_status: str
    days_until_deadline: int


def follow_up_status(deadline: date, today: date) -> tuple[str, int]:
    remaining = (deadline - today).days
    if remaining < 0:
        return "overdue", remaining
    if remaining <= 7:
        return "due_soon", remaining
    return "scheduled", remaining


class SignedDocumentDelivery:
    def __init__(self, images: Any, storage: Any, bucket: str) -> None:
        self._images = images
        self._storage = storage
        self._bucket = bucket

    def prepare(self) -> None:
        self._storage.create_bucket(self._bucket)

    def deliver(
        self,
        intake: MatterIntake,
        *,
        today: date,
        expires_seconds: int = 900,
    ) -> DeliveryReceipt:
        status, remaining = follow_up_status(intake.deadline, today)
        prompt = (
            "Create a clean legal matter delivery image for a client portal. "
            f"Document: {intake.document_title}. Signed: {intake.signed_on.isoformat()}. "
            f"Visual direction: {intake.visual_brief}. "
            "Use restrained professional typography and no law firm logo."
        )
        image_base64 = self._images.generate_png(prompt)
        request_id = hashlib.sha256(
            f"{intake.matter_id}:{intake.document_title}:{intake.signed_on}".encode()
        ).hexdigest()[:24]
        object_key = f"matters/{intake.matter_id}/signed-{request_id}.png"
        self._storage.put_png(self._bucket, object_key, image_base64, request_id)
        download_url = self._storage.presign_download(
            self._bucket, object_key, expires_seconds
        )
        return DeliveryReceipt(
            matter_id=intake.matter_id,
            object_key=object_key,
            download_url=download_url,
            expires_seconds=expires_seconds,
            follow_up_status=status,
            days_until_deadline=remaining,
        )
