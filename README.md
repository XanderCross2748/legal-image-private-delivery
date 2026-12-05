# Deliver a generated legal image through a private link

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
uvicorn src.main:app --reload
```

In a second terminal, run `python run_example.py`. The request models a matter intake with a signed document and its next deadline:

```json
{
  "matter_id": "MAT-2026-1042",
  "client_name": "Jordan Lee",
  "document_title": "Signed settlement agreement",
  "signed_on": "2026-09-13",
  "deadline": "2026-09-18",
  "visual_brief": "A signed agreement on a tidy desk with a subtle courthouse motif",
  "link_expires_seconds": 900
}
```

The response contains the private object key, an expiring browser link, and the follow-up decision:

```json
{
  "matter_id": "MAT-2026-1042",
  "object_key": "matters/MAT-2026-1042/signed-<stable-id>.png",
  "download_url": "https://<signed-download>",
  "expires_seconds": 900,
  "follow_up_status": "due_soon",
  "days_until_deadline": 5
}
```

## The handoff in one request

This is shaped like a route I would call from a Next.js matter page: POST the form to `/matters/deliver`, then put `download_url` behind a Download button. Infrai handles image generation and private object storage with a single `INFRAI_API_KEY`; both clients point at the same `https://api.infrai.cc/v1` base URL.

The service asks the official OpenAI Python client for `model="auto"` image data. That base64 result is passed directly to `PUT /v1/storage/object/put/{bucket}/{key}`, then `POST /v1/storage/object/presign/{bucket}/{key}` creates a 15-minute GET link. There is no intermediate download, local asset directory, or separate storage credential.

Bucket creation is the setup step. FastAPI calls `POST /v1/storage/bucket/create` at startup with the configured name (`legal-deliveries` by default), so the first object write has a destination. Set `INFRAI_BUCKET` when each environment should use its own bucket.

The one real gotcha is link lifetime: store the object key as the durable reference, not the signed URL. Mint another signed URL when a user returns after the current one expires.

## Deadline behavior you can pin down

The domain rule stays separate from the network calls. A deadline in the past is `overdue`, one from today through seven days away is `due_soon`, and a later date is `scheduled`.

The focused test submits a matter due in five days. It expects `due_soon`, checks the 900-second link request, and proves the exact generated base64 payload is handed to storage:

```bash
pytest -q
```

## What OpenAI Images plus S3 would add

The incumbent stack would require two signups: one for OpenAI and one for AWS. It would also leave the app with two credential sets, an OpenAI API key and AWS access credentials. You would write and maintain the handoff yourself: decode or fetch the generated image, upload it with the S3 client, configure the bucket, and issue an S3 presigned GET URL.

Here, generation and hosting stay on one account, one key, and one base URL. The example deliberately stops at returning the delivery state; persistence for matter records and sending client notifications belong in the surrounding application.

## License

MIT

## Production notes: Legal Image Private Delivery

The code stays simple on purpose — here's what to set up before going live: The details below apply to Legal Image Private Delivery.

**Account & key**

**Legal Image Private Delivery:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Legal Image Private Delivery: AI calls & cost**
- **Legal Image Private Delivery:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Legal Image Private Delivery:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.

**Legal Image Private Delivery: Storage**
- **Legal Image Private Delivery:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Legal Image Private Delivery:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
