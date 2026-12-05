import http.client
import importlib.util
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image


MODULE_PATH = Path(__file__).resolve().parents[1] / "pixiv_downloader.py"
SPEC = importlib.util.spec_from_file_location("pixiv_downloader_appearance_api", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class AppearanceApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.state_root = base / "state"
        self.download_root = base / "downloads"
        self.download_root.mkdir()
        self.token = "t" * 40
        config = SimpleNamespace(
            api_token=self.token, download_root=self.download_root,
            state_root=self.state_root, web_root=base,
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

    def request(self, method, path, body=None, headers=None, authorized=True):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        request_headers = {"Authorization": f"Bearer {self.token}"} if authorized else {}
        request_headers.update(headers or {})
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        status = response.status
        content_type = response.getheader("Content-Type")
        data = response.read()
        connection.close()
        return status, content_type, data

    @staticmethod
    def png_bytes(color=(50, 80, 130, 180)):
        output = io.BytesIO()
        Image.new("RGBA", (32, 20), color).save(output, format="PNG")
        return output.getvalue()

    def test_upload_is_shared_and_reset_restores_default(self):
        status, _, data = self.request("GET", "/api/v1/appearance", authorized=False)
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(data)["custom_background"])
        self.assertEqual(self.request("GET", "/api/v1/appearance/background", authorized=False)[0], 404)

        status, _, data = self.request(
            "POST", "/api/v1/appearance/background", self.png_bytes(),
            {"Content-Type": "image/png"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(data)["custom_background"])
        path = self.state_root / "site-background.jpg"
        self.assertTrue(path.is_file())
        with Image.open(path) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (32, 20))
        status, content_type, served = self.request("GET", "/api/v1/appearance/background", authorized=False)
        self.assertEqual((status, content_type), (200, "image/jpeg"))
        self.assertEqual(served, path.read_bytes())
        self.assertTrue(json.loads(self.request("GET", "/api/v1/appearance", authorized=False)[2])["custom_background"])

        self.assertEqual(self.request("POST", "/api/v1/appearance/background/reset")[0], 200)
        self.assertFalse(path.exists())
        self.assertFalse(json.loads(self.request("GET", "/api/v1/appearance", authorized=False)[2])["custom_background"])
        self.assertEqual(list(self.download_root.iterdir()), [])

    def test_invalid_and_unauthorized_uploads_do_not_replace_background(self):
        original = self.png_bytes()
        self.assertEqual(self.request("POST", "/api/v1/appearance/background", original, {"Content-Type": "image/png"})[0], 200)
        saved = (self.state_root / "site-background.jpg").read_bytes()

        self.assertEqual(self.request("POST", "/api/v1/appearance/background", original, {"Content-Type": "image/png"}, authorized=False)[0], 401)
        self.assertEqual(self.request("POST", "/api/v1/appearance/background", original, {"Content-Type": "image/png", "Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.request("POST", "/api/v1/appearance/background", b"not an image", {"Content-Type": "image/png"})[0], 400)
        self.assertEqual(self.request("POST", "/api/v1/appearance/background", original, {"Content-Type": "image/svg+xml"})[0], 415)
        self.assertEqual(self.request("POST", "/api/v1/appearance/background/reset", authorized=False)[0], 401)
        self.assertEqual((self.state_root / "site-background.jpg").read_bytes(), saved)


if __name__ == "__main__":
    unittest.main()
