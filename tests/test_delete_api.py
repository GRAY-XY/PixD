import importlib.util
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace


MODULE_PATH = Path(__file__).resolve().parents[1] / "pixiv_downloader.py"
SPEC = importlib.util.spec_from_file_location("pixiv_downloader_delete_api", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FakeStore:
    max_jobs = 20

    def __init__(self, jobs=None):
        self.jobs = jobs or []

    def list(self, limit=50):
        return self.jobs if limit is None else self.jobs[:limit]


class DeleteApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.root = base / "downloads"
        self.state = base / "state"
        self.folder = self.root / "待删除作品 - 987654321"
        self.folder.mkdir(parents=True)
        (self.folder / "987654321.pdf").write_bytes(b"%PDF-test")
        (self.folder / "meta.json").write_text(
            json.dumps({"id": "987654321", "title": "待删除作品", "downloadedAt": "2026-09-23T12:00:00Z"}),
            encoding="utf-8",
        )
        self.token = "t" * 40
        self.store = FakeStore()
        config = SimpleNamespace(
            api_token=self.token,
            download_root=self.root,
            state_root=self.state,
            web_root=base,
        )
        self.server = MODULE.ApiServer(
            ("127.0.0.1", 0),
            MODULE.ApiHandler,
            config,
            self.store,
            SimpleNamespace(queue=SimpleNamespace(qsize=lambda: 0)),
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        relative = self.folder.relative_to(self.root).as_posix()
        self.identifier = MODULE.ApiHandler._pdf_id(relative)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, path, method="GET", body=None):
        request = urllib.request.Request(
            self.base_url + path,
            data=(json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else b"") if method == "POST" else None,
            method=method,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        return urllib.request.urlopen(request, timeout=3)

    def test_delete_endpoint_moves_work_and_hides_old_link(self):
        with self.request(f"/api/v1/works/{self.identifier}/delete", method="POST") as response:
            payload = json.load(response)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["recoverable"])
        self.assertFalse(self.folder.exists())
        self.assertTrue((self.root / ".trash" / payload["trash_name"]).is_dir())

        with self.request("/api/v1/trash") as response:
            items = json.load(response)["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "待删除作品")
        self.assertGreater(items[0]["bytes"], 0)
        self.assertEqual(MODULE.ApiHandler._pdf_id(payload["trash_name"]), items[0]["id"])

        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request(f"/api/v1/works/{self.identifier}")
        self.assertEqual(raised.exception.code, 404)

    def test_delete_endpoint_rejects_processing_work(self):
        self.store.jobs = [{"artwork_id": "987654321", "state": "DOWNLOADING"}]
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request(f"/api/v1/works/{self.identifier}/delete", method="POST")
        self.assertEqual(raised.exception.code, 409)
        self.assertTrue(self.folder.is_dir())

    def test_restore_rejects_existing_work_without_overwrite(self):
        with self.request(f"/api/v1/works/{self.identifier}/delete", method="POST") as response:
            trash_name = json.load(response)["trash_name"]
        self.folder.mkdir()
        marker = self.folder / "keep.txt"
        marker.write_text("do not replace", encoding="utf-8")
        trash_id = MODULE.ApiHandler._pdf_id(trash_name)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request(f"/api/v1/trash/{trash_id}/restore", method="POST")
        self.assertEqual(raised.exception.code, 409)
        self.assertEqual(marker.read_text(encoding="utf-8"), "do not replace")
        self.assertTrue((self.root / ".trash" / trash_name).is_dir())

    def test_restore_and_permanent_delete(self):
        with self.request(f"/api/v1/works/{self.identifier}/delete", method="POST") as response:
            trash_name = json.load(response)["trash_name"]
        trash_id = MODULE.ApiHandler._pdf_id(trash_name)
        with self.request(f"/api/v1/trash/{trash_id}/restore", method="POST") as response:
            self.assertEqual(json.load(response)["action"], "restore")
        self.assertTrue(self.folder.is_dir())
        with self.request("/api/v1/trash") as response:
            self.assertEqual(json.load(response)["items"], [])

        with self.request(f"/api/v1/works/{self.identifier}/delete", method="POST") as response:
            trash_name = json.load(response)["trash_name"]
        trash_id = MODULE.ApiHandler._pdf_id(trash_name)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request(f"/api/v1/trash/{trash_id}/purge", method="POST", body={"confirm": "no"})
        self.assertEqual(raised.exception.code, 400)
        self.assertTrue((self.root / ".trash" / trash_name).is_dir())
        with self.request(f"/api/v1/trash/{trash_id}/purge", method="POST", body={"confirm": "永久删除"}) as response:
            self.assertEqual(json.load(response)["action"], "purge")
        self.assertFalse((self.root / ".trash" / trash_name).exists())
        with self.request("/api/v1/trash") as response:
            self.assertEqual(json.load(response)["items"], [])

    def test_trash_identifier_cannot_escape(self):
        escaped = MODULE.ApiHandler._pdf_id("../outside__deleted_20260924T000000Z_12345678")
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request(f"/api/v1/trash/{escaped}/restore", method="POST")
        self.assertEqual(raised.exception.code, 404)

    def test_all_jobs_is_not_truncated_to_100(self):
        self.store.jobs = [
            {"job_id": f"{index:032x}", "created_at": f"2026-09-24T{index % 24:02d}:00:00Z"}
            for index in range(130)
        ]
        with self.request("/api/v1/jobs?limit=all") as response:
            self.assertEqual(len(json.load(response)["jobs"]), 130)
        with self.request("/api/v1/jobs?limit=20") as response:
            self.assertEqual(len(json.load(response)["jobs"]), 20)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request("/api/v1/jobs?limit=invalid")
        self.assertEqual(raised.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
