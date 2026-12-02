import logging

from connections import connect_gold, connect_lakebase


def main() -> None:
    from logging_config import configure_logging

    configure_logging()
    lakebase = connect_lakebase()
    try:
        assert lakebase.run("SELECT 1")[0][0] == 1
    finally:
        lakebase.close()

    gold = connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute("SELECT 1")
            assert cursor.fetchone()[0] == 1
    finally:
        gold.close()

    logging.getLogger(__name__).info("Gold and Lakebase connections succeeded")


if __name__ == "__main__":
    main()
