import unittest
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.ad_networks import (
    create_ad_network, delete_ad_network, get_ad_network,
    list_ad_networks, update_ad_network,
)
from app.api.schemas.ad_networks import AdNetworkCreate, AdNetworkUpdate
from app.models import AdNetwork


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, network=None, rows=None, reference_count=0):
        self.network = network
        self.rows = rows or []
        self.reference_count = reference_count
        self.added = []
        self.deleted = []
        self.commits = 0
        self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is AdNetwork and self.network and self.network.id == object_id:
            return self.network
        return None

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, obj):
        return None

    async def execute(self, statement):
        self.last_statement = statement
        return FakeResult(self.rows)

    async def scalar(self, statement):
        self.last_statement = statement
        return self.reference_count

    async def delete(self, obj):
        self.deleted.append(obj)


class AdNetworkSchemaTests(unittest.TestCase):
    def test_create_strips_name_and_accepts_https_website(self):
        item = AdNetworkCreate(name=" Taboola ", website=" https://taboola.com ")
        self.assertEqual(item.name, "Taboola")
        self.assertEqual(item.website, "https://taboola.com")

    def test_create_rejects_invalid_website(self):
        with self.assertRaises(ValidationError):
            AdNetworkCreate(name="Taboola", website="javascript:alert(1)")

    def test_create_rejects_website_credentials(self):
        with self.assertRaises(ValidationError):
            AdNetworkCreate(name="Taboola", website="https://user:pass@example.com")

    def test_create_rejects_blank_name(self):
        with self.assertRaises(ValidationError):
            AdNetworkCreate(name="   ")

    def test_update_allows_partial_payload(self):
        self.assertEqual(
            AdNetworkUpdate(status="paused").model_dump(exclude_unset=True),
            {"status": "paused"},
        )

    def test_update_rejects_null_required_fields(self):
        for field in ("name", "status"):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    AdNetworkUpdate(**{field: None})

    def test_update_allows_clearing_optional_website(self):
        self.assertEqual(AdNetworkUpdate(website=None).model_dump(exclude_unset=True), {"website": None})


class AdNetworkEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.network = SimpleNamespace(
            id=uuid4(), name="Taboola", website="https://taboola.com",
            status="active",
        )

    async def test_create_network(self):
        db = FakeDB()
        result = await create_ad_network(AdNetworkCreate(name="Taboola"), db)
        self.assertEqual(result.name, "Taboola")
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.commits, 1)

    async def test_list_networks(self):
        db = FakeDB(rows=[self.network])
        result = await list_ad_networks(None, None, 50, 0, db)
        self.assertEqual(result, [self.network])
        self.assertIsNotNone(db.last_statement)

    async def test_get_network(self):
        self.assertIs(await get_ad_network(self.network.id, FakeDB(network=self.network)), self.network)

    async def test_get_unknown_network_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await get_ad_network(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_network(self):
        db = FakeDB(network=self.network)
        result = await update_ad_network(self.network.id, AdNetworkUpdate(status="paused"), db)
        self.assertIs(result, self.network)
        self.assertEqual(self.network.status, "paused")
        self.assertEqual(db.commits, 1)

    async def test_update_unknown_network_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await update_ad_network(uuid4(), AdNetworkUpdate(status="paused"), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_delete_network_without_references(self):
        db = FakeDB(network=self.network)
        await delete_ad_network(self.network.id, db)
        self.assertEqual(db.deleted, [self.network])
        self.assertEqual(db.commits, 1)

    async def test_delete_network_with_references_is_blocked(self):
        db = FakeDB(network=self.network, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_ad_network(self.network.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])
        self.assertEqual(db.commits, 0)

    async def test_delete_unknown_network_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await delete_ad_network(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
