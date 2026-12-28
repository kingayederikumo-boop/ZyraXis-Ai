"""Regression tests for production migration safety."""
from pathlib import Path
import re
import unittest


class ProductionMigrationSafetyTests(unittest.TestCase):
    def test_tier_migration_never_rewrites_live_quotas(self):
        migration = (
            Path(__file__).resolve().parents[1]
            / "migrations"
            / "versions"
            / "0003_subscription_tiers_and_media_quotas.py"
        ).read_text(encoding="utf-8")

        forbidden = (
            r"\bDELETE\s+FROM\s+feature_limits\b",
            r"\bTRUNCATE\s+(?:TABLE\s+)?feature_limits\b",
            r"\bbulk_insert\s*\(",
            r"\bQUOTAS\s*=",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, migration, re.IGNORECASE))

        self.assertIn('revision = "0003"', migration)
        self.assertIn('down_revision = "0002"', migration)


if __name__ == "__main__":
    unittest.main()
