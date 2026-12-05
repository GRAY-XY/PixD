import importlib.util
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


MODULE_PATH = Path(__file__).resolve().parents[1] / "pixiv_downloader.py"
SPEC = importlib.util.spec_from_file_location("pixiv_downloader_folder_api", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FolderApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.root = base / "downloads"
        self.state = base / "state"
        self.work = self.root / "测试作品 - 987654321"
        self.work.mkdir(parents=True)
        (self.work / "987654321.pdf").write_bytes(b"%PDF-test")
        (self.work / "meta.json").write_text(
            json.dumps({"id": "987654321", "title": "测试作品"}), encoding="utf-8"
        )
        self.work_id = MODULE.ApiHandler._pdf_id(self.work.name)
        self.token = "t" * 40
        config = SimpleNamespace(api_token=self.token, download_root=self.root, state_root=self.state, web_root=base)
        self.server = MODULE.ApiServer(
            ("127.0.0.1", 0), MODULE.ApiHandler, config,
            SimpleNamespace(max_jobs=20, list=lambda limit=50: []),
            SimpleNamespace(queue=SimpleNamespace(qsize=lambda: 0)),
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, path, body=None):
        method = "POST" if body is not None else "GET"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self.base_url + path, method=method, data=data,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.load(response)

    def test_create_assign_rename_persist_and_delete_folder(self):
        folder = self.request("/api/v1/folders", {"name": " 漫画 "})["folder"]
        self.assertEqual(folder["name"], "漫画")
        self.assertTrue((self.state / "library-tags.json").is_file())
        self.assertFalse((self.state / "library-folders.json").exists())
        self.request(f"/api/v1/works/{self.work_id}/folder", {"folder_id": folder["id"]})
        work = self.request("/api/v1/works")["works"][0]
        self.assertEqual(work["folder_id"], folder["id"])
        self.assertEqual(self.request(f"/api/v1/works/{self.work_id}")["folder_id"], folder["id"])

        renamed = self.request(f"/api/v1/folders/{folder['id']}/rename", {"name": "长篇"})["folder"]
        self.assertEqual(renamed["name"], "长篇")
        reloaded = MODULE.TagStore(self.state / "library-tags.json", self.state / "library-folders.json")
        self.assertEqual(reloaded.snapshot()[1][self.work_id], [folder["id"]])
        self.assertEqual(reloaded.snapshot()[0][0]["name"], "长篇")

        self.request(f"/api/v1/folders/{folder['id']}/delete", {})
        self.assertIsNone(self.request("/api/v1/works")["works"][0]["folder_id"])
        self.assertTrue(self.work.is_dir())
        self.assertTrue((self.work / "987654321.pdf").is_file())

    def test_soft_delete_and_restore_keep_assignment(self):
        folder = self.request("/api/v1/folders", {"name": "插画"})["folder"]
        self.request(f"/api/v1/works/{self.work_id}/folder", {"folder_id": folder["id"]})
        deleted = self.request(f"/api/v1/works/{self.work_id}/delete", {})
        self.assertEqual(self.request("/api/v1/works")["works"], [])
        trash_id = MODULE.ApiHandler._pdf_id(deleted["trash_name"])
        self.request(f"/api/v1/trash/{trash_id}/restore", {})
        self.assertEqual(self.request("/api/v1/works")["works"][0]["folder_id"], folder["id"])

    def test_reject_duplicate_missing_and_invalid(self):
        folder = self.request("/api/v1/folders", {"name": "漫画"})["folder"]
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request("/api/v1/folders", {"name": " 漫画 "})
        self.assertEqual(raised.exception.code, 409)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request("/api/v1/folders", {"name": " "})
        self.assertEqual(raised.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request(f"/api/v1/works/{self.work_id}/folder", {"folder_id": "0" * 32})
        self.assertEqual(raised.exception.code, 404)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request(f"/api/v1/works/invalid/folder", {"folder_id": folder["id"]})
        self.assertEqual(raised.exception.code, 404)

    def test_failed_catalog_write_rolls_back_memory(self):
        store = self.server.folder_store
        with mock.patch.object(MODULE, "atomic_json", side_effect=PermissionError("read-only")):
            with self.assertRaises(PermissionError):
                store.create("不可保存")
        self.assertEqual(store.snapshot(), ([], {}))
        self.assertFalse((self.state / "library-tags.json").exists())


if __name__ == "__main__":
    unittest.main()
