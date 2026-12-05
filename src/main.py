from __future__ import annotations

import os
from datetime import date

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .legal_delivery import (
    DeliveryReceipt,
    InfraiError,
    InfraiImageGenerator,
    InfraiStorage,
    MatterIntake,
    SignedDocumentDelivery,
)


class MatterIntakeRequest(BaseModel):
    matter_id: str = Field(min_length=1, max_length=80)
    client_name: str = Field(min_length=1, max_length=120)
    document_title: str = Field(min_length=1, max_length=160)
    signed_on: date
    deadline: date
    visual_brief: str = Field(min_length=1, max_length=600)
    link_expires_seconds: int = Field(default=900, ge=60, le=86400)


class DeliveryResponse(BaseModel):
    matter_id: str
    object_key: str
    download_url: str
    expires_seconds: int
    follow_up_status: str
    days_until_deadline: int


def build_service() -> SignedDocumentDelivery:
    api_key = os.environ["INFRAI_API_KEY"]
    bucket = os.environ.get("INFRAI_BUCKET", "legal-deliveries")
    return SignedDocumentDelivery(
        InfraiImageGenerator(api_key),
        InfraiStorage(api_key),
        bucket,
    )


app = FastAPI(title="Legal image delivery")


@app.on_event("startup")
def prepare_storage() -> None:
    build_service().prepare()


@app.post("/matters/deliver", response_model=DeliveryResponse)
def deliver_matter(request: MatterIntakeRequest) -> DeliveryResponse:
    service = build_service()
    try:
        receipt: DeliveryReceipt = service.deliver(
            MatterIntake(
                matter_id=request.matter_id,
                client_name=request.client_name,
                document_title=request.document_title,
                signed_on=request.signed_on,
                deadline=request.deadline,
                visual_brief=request.visual_brief,
            ),
            today=date.today(),
            expires_seconds=request.link_expires_seconds,
        )
    except InfraiError as exc:
        status = exc.status_code if 400 <= exc.status_code < 500 else 502
        raise HTTPException(
            status_code=status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    return DeliveryResponse(**receipt.__dict__)
