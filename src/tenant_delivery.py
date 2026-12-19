"""Provision a tenant hostname and prepare its asset upload URL."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class TenantRequest:
    tenant: str
    hostname: str
    asset_key: str
    bucket: str
    zone_domain: str


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc"):
        self.key = key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None,
                query: dict[str, str] | None = None) -> dict[str, Any]:
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        body = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            url, data=body, method=method,
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
                    if not envelope.get("ok"):
                        error = envelope.get("error", {})
                        raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
                    return envelope
            except urllib.error.HTTPError as error:
                try:
                    envelope = json.loads(error.read().decode())
                except json.JSONDecodeError:
                    raise InfraiError("HTTP_ERROR", error.reason, error.code) from error
                if not envelope.get("ok"):
                    detail = envelope.get("error", {})
                    if error.code == 429 and attempt < 2:
                        delay = float(error.headers.get("Retry-After", 2 ** attempt))
                        time.sleep(delay)
                        continue
                    raise InfraiError(detail.get("code", "REQUEST_REJECTED"), detail, error.code)
                return envelope
            except urllib.error.URLError as error:
                if attempt == 2:
                    raise InfraiError("TRANSPORT_ERROR", str(error.reason), 0) from error
                time.sleep(2 ** attempt)
        raise InfraiError("REQUEST_REJECTED", "retry budget exhausted", 0)


def provision_tenant(client: InfraiClient, request: TenantRequest) -> dict[str, str]:
    """Return the hostname and a signed PUT URL for one tenant asset."""
    domain = client.request("POST", "/v1/dns/domain/add", {"domain": request.zone_domain})
    zone_id = domain["data"]["zone_id"]
    client.request("PUT", "/v1/dns/record/upsert", {
        "zone_id": zone_id,
        "record_type": "CNAME",
        "name": request.hostname,
        "content": "edge.infrai.cc",
        "ttl": 300,
        "metadata": {"request_id": f"tenant-host:{request.tenant}"},
    })
    signed = client.request(
        "POST",
        f"/v1/storage/object/presign/{urllib.parse.quote(request.bucket, safe='')}/{urllib.parse.quote(request.asset_key, safe='')}",
        {"op": "put", "expires_seconds": 900, "content_type": "application/zip",
         "idempotency_key": f"asset-upload:{request.tenant}:{request.asset_key}"},
    )
    return {"hostname": request.hostname, "upload_url": signed["data"]["url"], "zone_id": zone_id}


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    request = TenantRequest(
        tenant=os.environ.get("TENANT_ID", "demo-creator"),
        hostname=os.environ.get("TENANT_HOSTNAME", "demo.example.com"),
        asset_key=os.environ.get("ASSET_KEY", "welcome-pack.zip"),
        bucket=os.environ.get("ASSET_BUCKET", "creator-assets"),
        zone_domain=os.environ["DNS_ZONE"],
    )
    result = provision_tenant(InfraiClient(key), request)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
