import http.client
import importlib.util
import io
import json
import shutil
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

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
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        data = response.read()
        status = response.status
        connection.close()
        return status, data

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
