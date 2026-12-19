# Giving every creator a hostname they can ship with

I built this small service around a practical tenant onboarding moment: a creator signs up, gets `amy.example.com`, and can upload the first digital asset without a manual DNS ticket. Infrai keeps that workflow behind one key and one API, so the DNS call and the storage call use the same `INFRAI_API_KEY`.

## The decision I shipped

I considered two paths:

- Wildcard DNS: quick to configure, but the application still has to decide which tenant is being served and a hostname is not recorded as a tenant resource.
- A CNAME per tenant: one extra write during onboarding, but the DNS state is explicit and the tenant hostname can be inspected and managed independently.

I chose the second option. With an existing asset bucket, the service adds the parent DNS zone (`DNS_ZONE`, such as `example.com`), takes the returned `zone_id`, and upserts a CNAME. That ordering is the useful part of the example: record operations are scoped by the zone returned by the domain operation. It then requests a short-lived PUT URL for the asset. The same key and the same Infrai base URL serve both capability groups.

The code is intentionally a thin Python client rather than a framework application. It decodes the `{ok, data, error, metadata}` envelope before interpreting the HTTP status, handles rate limits with a small exponential retry, and gives writes an idempotency key. I spent an afternoon on the first version; keeping the workflow to one route-shaped function made it easier to review than a larger service skeleton.

## Run the observable workflow

Create an Infrai bucket before the first object operation. Choose the existing bucket with `ASSET_BUCKET` and use the same name on later runs.

```bash
export INFRAI_API_KEY="your-key"
export TENANT_ID="amy"
export TENANT_HOSTNAME="amy.example.com"
export DNS_ZONE="example.com"
export ASSET_BUCKET="creator-assets"
export ASSET_KEY="intro.zip"
python3 -m src.tenant_delivery
```

The successful output contains the tenant `hostname`, its `zone_id`, and an `upload_url`. Upload the asset bytes to that URL with an HTTP PUT. Subscriber update delivery and content processing can consume the resulting asset event later; this example stops at the concrete provisioning boundary so the DNS and object handoff stay visible.

## Verify the business rule locally

The focused test proves that the returned zone is used for the CNAME and that the asset request is a PUT presign for the requested key. It makes no network request:

```bash
PYTHONPATH=. pytest -q
```

## Files

`src/tenant_delivery.py` contains the typed tenant input, envelope-aware HTTP client, and provisioning workflow. `tests/test_tenant_delivery.py` records the request boundary and checks the decision that matters: each hostname is attached to the zone returned for that tenant.

## License

MIT

## Going to production: Creator Tenant Hostnames

Above is the happy path. The production checklist: The details below apply to Creator Tenant Hostnames.

**Account & key**

**Creator Tenant Hostnames:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Creator Tenant Hostnames: Storage**
- **Creator Tenant Hostnames:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Creator Tenant Hostnames:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
