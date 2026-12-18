import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.assets import create_asset, delete_asset, get_asset, list_assets, update_asset
from app.api.schemas.assets import AssetCreate, AssetUpdate
from app.models import AdCreative, AdObservation, Asset, LandingPage


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, asset=None, rows=None, reference_count=0):
        self.asset = asset
        self.rows = rows or []
        self.reference_count = reference_count
        self.added, self.deleted = [], []
        self.commits = self.rollbacks = 0

    async def get(self, model, object_id):
        return self.asset if model is Asset and self.asset is not None and self.asset.id == object_id else None

    def add(self, obj):
        self.added.append(obj)

    async def execute(self, statement):
        return FakeResult(self.rows)

    async def scalar(self, statement):
        return self.reference_count

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, obj):
        return None

    async def delete(self, obj):
        self.deleted.append(obj)


class AssetSchemaTests(unittest.TestCase):
    def test_normalizes_asset_type_and_hash(self):
        asset = AssetCreate(asset_type=" Screenshot ", sha256="A" * 64)
        self.assertEqual(asset.asset_type, "screenshot")
        self.assertEqual(asset.sha256, "a" * 64)

    def test_rejects_invalid_hash(self):
        with self.assertRaises(ValidationError):
            AssetCreate(asset_type="image", sha256="not-a-hash")

    def test_rejects_negative_size_and_nonpositive_dimensions(self):
        for values in ({"file_size_bytes": -1}, {"width": 0}, {"height": -2}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                AssetCreate(asset_type="image", sha256="a" * 64, **values)

    def test_rejects_non_http_or_credential_public_url(self):
        for url in ("javascript:alert(1)", "https://user:pass@example.com/file"):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                AssetCreate(asset_type="image", sha256="a" * 64, public_url=url)

    def test_update_rejects_null_sha_and_metadata(self):
        for values in ({"sha256": None}, {"metadata": None}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                AssetUpdate(**values)


class AssetEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        self.asset = SimpleNamespace(
            id=uuid4(), asset_type="screenshot", storage_provider=None, storage_key=None,
            public_url=None, mime_type="image/png", file_size_bytes=100, sha256="a" * 64,
            width=1200, height=800, captured_at=now, extra_data={},
            created_at=now,
        )

    async def test_create_asset(self):
        db = FakeDB()
        result = await create_asset(AssetCreate(asset_type="image", sha256="b" * 64), db)
        self.assertEqual(result.asset_type, "image")
        self.assertEqual(db.commits, 1)

    async def test_list_assets(self):
        db = FakeDB(rows=[self.asset])
        result = await list_assets(
            asset_type=None, mime_type=None, storage_provider=None, sha256=None, search=None,
            captured_after=None, captured_before=None, limit=50, offset=0, db=db,
        )
        self.assertEqual(result, [self.asset])

    async def test_list_rejects_invalid_hash(self):
        with self.assertRaises(HTTPException) as error:
            await list_assets(
                asset_type=None, mime_type=None, storage_provider=None, sha256="z" * 64, search=None,
                captured_after=None, captured_before=None, limit=50, offset=0, db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)

    async def test_get_asset(self):
        self.assertIs(await get_asset(self.asset.id, FakeDB(asset=self.asset)), self.asset)

    async def test_update_asset(self):
        db = FakeDB(asset=self.asset)
        result = await update_asset(self.asset.id, AssetUpdate(asset_type="image"), db)
        self.assertEqual(result.asset_type, "image")
        self.assertEqual(db.commits, 1)

    async def test_delete_unreferenced_asset(self):
        db = FakeDB(asset=self.asset)
        await delete_asset(self.asset.id, db)
        self.assertEqual(db.deleted, [self.asset])
        self.assertEqual(db.commits, 1)

    async def test_delete_referenced_asset_is_blocked(self):
        db = FakeDB(asset=self.asset, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_asset(self.asset.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])


if __name__ == "__main__":
    unittest.main()
