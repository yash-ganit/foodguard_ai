"""Live connection check against real Databricks/Lakebase.

Opt-in: set RUN_CONNECTION_TESTS=1 and configure
backend/foodguard_apis/.env before running.
"""

import os
import unittest

from connections import connect_gold, connect_lakebase


@unittest.skipUnless(
    os.getenv("RUN_CONNECTION_TESTS"),
    "Set RUN_CONNECTION_TESTS=1 with real credentials to run",
)
class LiveConnectionTests(unittest.TestCase):
    def test_lakebase_connection(self) -> None:
        lakebase = connect_lakebase()
        try:
            assert lakebase.run("SELECT 1")[0][0] == 1
        finally:
            lakebase.close()

    def test_gold_connection(self) -> None:
        gold = connect_gold()
        try:
            with gold.cursor() as cursor:
                cursor.execute("SELECT 1")
                assert cursor.fetchone()[0] == 1
        finally:
            gold.close()


if __name__ == "__main__":
    unittest.main()
