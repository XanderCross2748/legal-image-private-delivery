from datetime import date

from src.legal_delivery import MatterIntake, SignedDocumentDelivery


class FakeImages:
    def generate_png(self, prompt: str) -> str:
        assert "Signed settlement agreement" in prompt
        return "aW1hZ2UtYnl0ZXM="


class RecordingStorage:
    def __init__(self) -> None:
        self.uploaded: tuple[str, str, str, str] | None = None

    def put_png(self, bucket: str, key: str, image_base64: str, request_id: str) -> None:
        self.uploaded = (bucket, key, image_base64, request_id)

    def presign_download(self, bucket: str, key: str, expires_seconds: int) -> str:
        assert bucket == "legal-deliveries"
        assert expires_seconds == 900
        return "https://download.example/signed"


def test_due_soon_matter_uploads_generated_image_and_returns_expiring_link() -> None:
    storage = RecordingStorage()
    service = SignedDocumentDelivery(FakeImages(), storage, "legal-deliveries")

    receipt = service.deliver(
        MatterIntake(
            matter_id="MAT-1042",
            client_name="Jordan Lee",
            document_title="Signed settlement agreement",
            signed_on=date(2026, 9, 10),
            deadline=date(2026, 9, 18),
            visual_brief="A restrained client portal cover",
        ),
        today=date(2026, 9, 13),
    )

    assert receipt.follow_up_status == "due_soon"
    assert receipt.days_until_deadline == 5
    assert receipt.download_url == "https://download.example/signed"
    assert storage.uploaded is not None
    assert storage.uploaded[0] == "legal-deliveries"
    assert storage.uploaded[2] == "aW1hZ2UtYnl0ZXM="
    assert storage.uploaded[1] == receipt.object_key


def test_storage_bucket_request_uses_documented_endpoint() -> None:
    import json

    import httpx

    from src.legal_delivery import InfraiStorage

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.infrai.cc/v1/storage/bucket/create"
        assert json.loads(request.content) == {
            "name": "test-bucket",
            "idempotency_key": "bucket-test-bucket",
        }
        return httpx.Response(200, json={"ok": True, "data": {}})

    storage = InfraiStorage("test-key", transport=httpx.MockTransport(handle))
    storage.create_bucket("test-bucket")
