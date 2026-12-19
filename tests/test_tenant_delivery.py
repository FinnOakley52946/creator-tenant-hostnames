from src.tenant_delivery import TenantRequest, provision_tenant


class RecordingClient:
    def __init__(self):
        self.calls = []

    def request(self, method, path, payload=None, query=None):
        self.calls.append((method, path, payload))
        if path == "/v1/dns/domain/add":
            return {"ok": True, "data": {"zone_id": "zone-7"}}
        if path.startswith("/v1/storage/object/presign/"):
            return {"ok": True, "data": {"url": "https://upload.example/asset"}}
        return {"ok": True, "data": {}}


def test_each_tenant_gets_a_cname_and_signed_asset_upload():
    client = RecordingClient()
    result = provision_tenant(client, TenantRequest("amy", "amy.example.com", "intro.zip", "creator-assets", "example.com"))

    assert result["hostname"] == "amy.example.com"
    assert result["zone_id"] == "zone-7"
    assert client.calls[0][2] == {"domain": "example.com"}
    assert client.calls[1][2]["name"] == "amy.example.com"
    assert client.calls[1][2]["zone_id"] == "zone-7"
    assert client.calls[1][2]["record_type"] == "CNAME"
    assert client.calls[2][0] == "POST"
    assert "intro.zip" in client.calls[2][1]
