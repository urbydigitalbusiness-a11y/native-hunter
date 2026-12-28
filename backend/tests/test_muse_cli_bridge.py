import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from app.muse_agents.cli import main
from app.muse_agents.contracts import LocalArtifact


class FakeAPI:
    def __init__(self):
        self.calls = []

    def upload_asset_file(self, *args):
        self.calls.append(("upload_asset_file", args))
        return {"id": "asset-123"}

    def ingest(self, payload):
        self.calls.append(("ingest", payload))
        return {"observation_id": "obs-123"}

    def resolve_landing_page(self, payload):
        self.calls.append(("resolve_landing_page", payload))
        return {"id": "landing-123"}

    def create_capture_run(self, payload):
        self.calls.append(("create_capture_run", payload))
        return {"id": "run-123"}

    def update_capture_run(self, run_id, payload):
        self.calls.append(("update_capture_run", run_id, payload))
        return {"id": run_id, "status": payload["status"]}

    def agent_log(self, *args, **kwargs):
        self.calls.append(("agent_log", args, kwargs))
        return {"id": "log-123"}

    def close(self):
        self.calls.append(("close",))


class MuseCliBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.api = FakeAPI()
        self.stdout = io.StringIO()

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, args):
        with contextlib.redirect_stdout(self.stdout):
            return main(["--queue", str(self.root / "queue.sqlite3"), *args],
                        api_factory=lambda: self.api)

    def payload_file(self, payload):
        path = self.root / "payload.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def test_local_artifact_hash_and_upload_command(self):
        file_path = self.root / "evidence.png"
        file_path.write_bytes(b"sample-image-bytes")
        artifact = LocalArtifact.from_path(str(file_path), "creative_image", "image/png")
        self.assertEqual(artifact.sha256, hashlib.sha256(b"sample-image-bytes").hexdigest())
        self.assertEqual(artifact.size_bytes, len(b"sample-image-bytes"))

        self.run_cli(["upload-asset", "creative_image", str(file_path), "image/png"])
        result = json.loads(self.stdout.getvalue())
        self.assertEqual(result["artifact"]["sha256"], artifact.sha256)
        self.assertEqual(result["asset"]["id"], "asset-123")
        self.assertEqual(self.api.calls[0][0], "upload_asset_file")
        self.assertEqual(self.api.calls[-1], ("close",))

    def test_ingestion_and_landing_commands_load_json_object(self):
        payload = {"idempotency_key": "stable", "ad": {}, "creative": {}, "observation": {}}
        path = self.payload_file(payload)
        self.run_cli(["ingest", path])
        self.assertEqual(self.api.calls[0], ("ingest", payload))
        self.stdout = io.StringIO()
        self.run_cli(["resolve-landing-page", self.payload_file({"url": "https://example.test"})])
        self.assertEqual(self.api.calls[2][0], "resolve_landing_page")

    def test_capture_run_lifecycle_and_agent_log(self):
        self.run_cli(["capture-run-open", self.payload_file({"publisher_page_id": "page-1"})])
        self.assertEqual(self.api.calls[0][0], "create_capture_run")
        self.run_cli(["capture-run-close", "run-123", self.payload_file({"status": "succeeded"})])
        self.assertEqual(self.api.calls[2], ("update_capture_run", "run-123", {"status": "succeeded"}))
        self.run_cli(["log-agent", "02 · Hunter", "ad_detected", "Candidate found",
                      "--context", '{"publisher":"A24"}', "--level", "warning",
                      "--capture-run-id", "run-123"])
        call = self.api.calls[4]
        self.assertEqual(call[0], "agent_log")
        self.assertEqual(call[2]["level"], "warning")
        self.assertEqual(call[2]["capture_run_id"], "run-123")

    def test_json_payload_must_be_an_object(self):
        path = self.root / "array.json"
        path.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "must be an object"):
            self.run_cli(["ingest", str(path)])


if __name__ == "__main__":
    unittest.main()
