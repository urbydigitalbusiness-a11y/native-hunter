import unittest

from sqlalchemy.orm import configure_mappers

from app.models import Base


class ModelMetadataTests(unittest.TestCase):
    def test_all_tables_use_application_schema(self):
        self.assertEqual(Base.metadata.schema, "native_hunter")
        self.assertGreaterEqual(len(Base.metadata.tables), 14)
        for table in Base.metadata.tables.values():
            self.assertEqual(table.schema, "native_hunter", table.name)

    def test_foreign_keys_stay_inside_application_schema(self):
        for table in Base.metadata.tables.values():
            for column in table.columns:
                for foreign_key in column.foreign_keys:
                    self.assertTrue(
                        foreign_key.target_fullname.startswith("native_hunter."),
                        f"{table.name}.{column.name} points outside native_hunter",
                    )

    def test_orm_relationships_configure(self):
        configure_mappers()

    def test_creative_can_be_reused_by_multiple_ads(self):
        association = Base.metadata.tables["native_hunter.ad_creative_assignments"]
        self.assertIn("ad_id", association.c)
        self.assertIn("creative_id", association.c)
        self.assertIn("ix_ad_creative_assignments_creative_id", {index.name for index in association.indexes})
        self.assertIn("fingerprint", Base.metadata.tables["native_hunter.ad_creatives"].c)


if __name__ == "__main__":
    unittest.main()
