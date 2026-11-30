from app.config import alerts_collection, devices_collection
from app.db.collections import ensure_indexes
from app.db.mongo import create_client, get_db


def main() -> None:
    client = create_client()
    try:
        db = get_db(client)
        ensure_indexes(db)
        print("Collections:", db.list_collection_names())
        print("Device indexes:", db[devices_collection].index_information())
        print("Alert indexes:", db[alerts_collection].index_information())
    finally:
        client.close()


if __name__ == "__main__":
    main()
