"""Vercel entry point. SQLite snapshots are stored in a private Blob store."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app import Handler
import store

OBJECT = "fixonce.sqlite3"


class handler(Handler):
    def handle_request(self):
        self.server = SimpleNamespace(
            hosted=True, server_port=443, warden_key=os.environ["FIXONCE_WARDEN_KEY"]
        )
        super().handle_request()

    do_GET = do_POST = handle_request

    def run_query(self, path, data, writing):
        token = os.environ.get("BLOB_READ_WRITE_TOKEN")
        if not token:
            raise store.Problem("The repair database is unavailable.", 503)
        store_id = token.split("_")[3]
        auth = {"Authorization": f"Bearer {token}"}
        url = f"https://{store_id}.private.blob.vercel-storage.com/{OBJECT}?cache=0"
        try:
            return self.query_snapshot(path, data, writing, url, auth)
        except (URLError, TimeoutError) as exc:
            print("FixOnce storage request failed:", getattr(exc, "code", type(exc).__name__))
            raise store.Problem("The repair database is temporarily unavailable.", 503) from exc

    def query_snapshot(self, path, data, writing, url, auth):
        for _ in range(4):
            with TemporaryDirectory() as folder:
                db_path = Path(folder) / OBJECT
                etag = None
                try:
                    with urlopen(Request(url, headers=auth), timeout=8) as response:
                        etag = response.headers["ETag"]
                        db_path.write_bytes(response.read())
                except HTTPError as exc:
                    if exc.code != 404:
                        raise
                    store.init(db_path)
                with store.connection(db_path, writing) as db:
                    store.migrate_locations(db)
                    result = self.route(db, path, data)
                if not writing and etag:
                    return result
                headers = {**auth, "x-api-version": "13", "x-vercel-blob-access": "private",
                           "x-content-type": "application/octet-stream", "x-add-random-suffix": "0",
                           "x-allow-overwrite": "1" if etag else "0"}
                if etag:
                    headers["x-if-match"] = etag
                upload = Request(f"https://vercel.com/api/blob/?pathname={OBJECT}",
                                 headers=headers, data=db_path.read_bytes(), method="PUT")
                try:
                    with urlopen(upload, timeout=8):
                        return result
                except HTTPError as exc:
                    if exc.code not in ({409, 412} if etag else {400, 409, 412}):
                        raise
        raise store.Problem("Another request updated the board. Try again.", 409)
