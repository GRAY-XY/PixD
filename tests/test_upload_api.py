import http.client
import importlib.util
import io
import json
import shutil
import tempfile
import threading
import unittest
import urllib.parse
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image


MODULE_PATH = Path(__file__).resolve().parents[1] / "pixiv_downloader.py"
SPEC = importlib.util.spec_from_file_location("pixiv_downloader_upload_api", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
PDF_BYTES = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n"


class UploadApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.root = base / "downloads"
        self.root.mkdir()
        self.token = "t" * 40
        config = SimpleNamespace(
            api_token=self.token, download_root=self.root, state_root=base / "state", web_root=base,
        )
        store = SimpleNamespace(max_jobs=20, list=lambda limit=50: [])
        downloader = SimpleNamespace(queue=SimpleNamespace(qsize=lambda: 0))
        self.server = MODULE.ApiServer(("127.0.0.1", 0), MODULE.ApiHandler, config, store, downloader)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        request_headers = {"Authorization": f"Bearer {self.token}"}
        request_headers.update(headers or {})
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def upload(self, name, body=PDF_BYTES, headers=None):
        path = "/api/v1/uploads?name=" + urllib.parse.quote(name)
        request_headers = {"Content-Type": "application/pdf"}
        request_headers.update(headers or {})
        status, data = self.request("POST", path, body=body, headers=request_headers)
        return status, json.loads(data)

    def test_upload_appears_in_library_and_preserves_bytes(self):
        status, result = self.upload("我的漫画.pdf")
        self.assertEqual(status, 201)
        work = result["work"]
        self.assertEqual(work["title"], "我的漫画")
        self.assertEqual(work["origin"], "upload")
        self.assertEqual(work["folder_id"], None)
        self.assertEqual(work["page_count"], 0)
        self.assertTrue(work["pdf"]["url"])
        self.assertEqual(work["source_url"], "")

        status, payload = self.request("GET", "/api/v1/works")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(payload)["works"]), 1)
        status, served = self.request("GET", work["pdf"]["url"])
        self.assertEqual(status, 200)
        self.assertEqual(served, PDF_BYTES)

        status, deleted = self.request("POST", f"/api/v1/works/{work['id']}/delete")
        self.assertEqual(status, 200)
        trash_name = json.loads(deleted)["trash_name"]
        trash_id = MODULE.ApiHandler._pdf_id(trash_name)
        status, _ = self.request("POST", f"/api/v1/trash/{trash_id}/restore")
        self.assertEqual(status, 200)
        status, served = self.request("GET", work["pdf"]["url"])
        self.assertEqual(status, 200)
        self.assertEqual(served, PDF_BYTES)

    @unittest.skipUnless(shutil.which("pdftoppm"), "pdftoppm is required for PDF cover rendering")
    def test_uploaded_pdf_cover_uses_first_page_and_is_cached(self):
        first = Image.new("RGB", (300, 420), (225, 60, 45))
        second = Image.new("RGB", (300, 420), (40, 75, 225))
        document = io.BytesIO()
        first.save(document, format="PDF", save_all=True, append_images=[second], resolution=72)
        pdf_bytes = document.getvalue()
        status, result = self.upload("两页测试.pdf", pdf_bytes)
        self.assertEqual(status, 201)
        work = result["work"]
        self.assertTrue(work["cover_url"])

        status, cover_bytes = self.request("GET", work["cover_url"])
        self.assertEqual(status, 200)
        with Image.open(io.BytesIO(cover_bytes)) as cover:
            self.assertEqual(cover.format, "JPEG")
            self.assertLessEqual(max(cover.size), 640)
            red, green, blue = cover.convert("RGB").getpixel((cover.width // 2, cover.height // 2))
            self.assertGreater(red, blue + 100)
        cache = self.server.config.state_root / "covers" / (
            MODULE.hashlib.sha256((work["id"] + ":pdf").encode("ascii")).hexdigest()[:32] + ".jpg"
        )
        self.assertEqual(cache.read_bytes(), cover_bytes)
        self.assertEqual(self.request("GET", work["pdf"]["url"])[1], pdf_bytes)

        status, deleted = self.request("POST", f"/api/v1/works/{work['id']}/delete")
        self.assertEqual(status, 200)
        self.assertFalse(cache.exists())

    def test_invalid_uploads_do_not_enter_library(self):
        self.assertEqual(self.upload("bad.pdf", b"<html>not pdf</html>")[0], 400)
        self.assertEqual(self.upload("bad.txt")[0], 400)
        self.assertEqual(self.upload("bad.pdf", headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.upload("empty.pdf", b"")[0], 400)
        status, _ = self.request(
            "POST", "/api/v1/uploads?name=bad.pdf", body=PDF_BYTES,
            headers={"Content-Type": "application/pdf", "Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)
        status, _ = self.request("GET", "/api/v1/works")
        self.assertEqual(json.loads(_)["works"], [])
        incoming = self.root / ".incoming"
        self.assertFalse(incoming.exists() and any(incoming.iterdir()))

    def test_oversize_rejected_before_reading_body(self):
        status, result = self.upload(
            "too-big.pdf", b"", headers={"Content-Length": str(MODULE.MAX_UPLOAD_BYTES + 1)}
        )
        self.assertEqual(status, 413)
        self.assertEqual(result["error"], "file_too_large")

    def test_staging_files_are_not_exposed_as_works(self):
        staging = self.root / ".incoming" / "unfinished"
        staging.mkdir(parents=True)
        (staging / "unfinished.pdf").write_bytes(PDF_BYTES)
        status, payload = self.request("GET", "/api/v1/works")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload)["works"], [])
        identifier = MODULE.ApiHandler._pdf_id(".incoming/unfinished")
        self.assertEqual(self.request("GET", f"/api/v1/works/{identifier}")[0], 404)

    def test_shelf_storage_counts_active_work_files(self):
        work = self.upload("容量样例.pdf")[1]["work"]
        folder = self.root / MODULE.ApiHandler._decode_id(work["id"])
        image = b"original image"
        (folder / "12345_p0.png").write_bytes(image)
        (folder / "unfinished.pdf.part").write_bytes(b"partial")
        deleted_id = self.upload("回收站容量.pdf")[1]["work"]["id"]
        self.assertEqual(self.request("POST", f"/api/v1/works/{deleted_id}/delete")[0], 200)

        status, data = self.request("GET", "/api/v1/works")
        self.assertEqual(status, 200)
        active, = json.loads(data)["works"]
        self.assertEqual(active["id"], work["id"])
        expected = len(PDF_BYTES) + len(image) + (folder / "meta.json").stat().st_size
        self.assertEqual(active["storage_bytes"], expected)

    def test_backup_exports_work_files_trash_and_ordered_tag_assignments(self):
        _, uploaded = self.upload("书架漫画.pdf")
        work_id = uploaded["work"]["id"]
        folder_name = MODULE.ApiHandler._decode_id(work_id)
        folder = self.root / folder_name
        (folder / "12345_p0.png").write_bytes(b"original image")
        (folder / "ugoira_12345.zip").write_bytes(b"original animation")
        (folder / "credentials.txt").write_text("not a work file")
        (folder / "download.pdf.part").write_bytes(b"unfinished download")
        tag_store = self.server.tag_store
        primary = tag_store.create("漫画")
        secondary = tag_store.create("已读")
        tag_store.reorder([secondary["id"], primary["id"]])
        tag_store.assign(work_id, [primary["id"], secondary["id"]])
        deleted_id = self.upload("回收站漫画.pdf")[1]["work"]["id"]
        status, deleted = self.request("POST", f"/api/v1/works/{deleted_id}/delete")
        self.assertEqual(status, 200)
        trash_name = json.loads(deleted)["trash_name"]
        incoming = self.root / ".incoming"
        (incoming / "unpublished.pdf").write_bytes(PDF_BYTES)
        stored_catalog = tag_store.path.read_bytes()

        status, data = self.request("GET", "/api/v1/library-backup")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read(f"downloads/{folder_name}/书架漫画.pdf"), PDF_BYTES)
            self.assertEqual(archive.read(f"downloads/{folder_name}/12345_p0.png"), b"original image")
            self.assertEqual(archive.read(f"downloads/{folder_name}/ugoira_12345.zip"), b"original animation")
            self.assertIn(f"downloads/{folder_name}/meta.json", archive.namelist())
            self.assertEqual(archive.read(f"downloads/.trash/{trash_name}/回收站漫画.pdf"), PDF_BYTES)
            self.assertNotIn(f"downloads/{folder_name}/credentials.txt", archive.namelist())
            self.assertNotIn(f"downloads/{folder_name}/download.pdf.part", archive.namelist())
            self.assertNotIn("downloads/.incoming/unpublished.pdf", archive.namelist())
            exported = json.loads(archive.read("library-tags.json"))
            self.assertEqual(exported, json.loads(stored_catalog))
            self.assertEqual([tag["name"] for tag in exported["tags"]], ["已读", "漫画"])
        self.assertEqual(tag_store.path.read_bytes(), stored_catalog)
        self.assertEqual(self.request("GET", "/api/v1/library-backup", headers={"Authorization": ""})[0], 401)

    def test_backup_reports_a_changed_file_as_an_interrupted_download(self):
        pdf = self.root / "example.pdf"
        pdf.write_bytes(PDF_BYTES)
        snapshot = MODULE.ApiHandler._backup_entries

        def replace_after_snapshot(root):
            entries = snapshot(root)
            pdf.write_bytes(PDF_BYTES + b"new version")
            return entries

        with patch.object(MODULE.ApiHandler, "_backup_entries", side_effect=replace_after_snapshot):
            with self.assertRaises(http.client.IncompleteRead):
                self.request("GET", "/api/v1/library-backup")
        self.assertEqual(self.request("GET", "/api/v1/library-backup")[0], 200)

    def test_pdf_reader_assets_are_served_from_fixed_paths(self):
        vendor = Path(self.temp.name) / "vendor"
        vendor.mkdir()
        (vendor / "pdf.mjs").write_bytes(b"pdf-library")
        (vendor / "pdf.worker.mjs").write_bytes(b"pdf-worker")
        self.assertEqual(self.request("GET", "/vendor/pdf.mjs"), (200, b"pdf-library"))
        self.assertEqual(self.request("GET", "/vendor/pdf.worker.mjs"), (200, b"pdf-worker"))
        self.assertEqual(self.request("GET", "/vendor/other.mjs")[0], 404)


if __name__ == "__main__":
    unittest.main()
