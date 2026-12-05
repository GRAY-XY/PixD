import concurrent.futures
import importlib.util
import json
import queue
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace


MODULE_PATH = Path(__file__).resolve().parents[1] / "pixiv_downloader.py"
SPEC = importlib.util.spec_from_file_location("pixiv_downloader_duplicate_jobs_api", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class QueueOnlyDownloader:
    def __init__(self, store):
        self.store = store
        self.queue = queue.Queue()

    def enqueue(self, value):
        job = self.store.create(str(value).strip(), MODULE.parse_artwork_id(value))
        self.queue.put(job["job_id"])
        return job


class DuplicateJobsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.download_root = base / "downloads"
        self.download_root.mkdir()
        self.state_root = base / "state"
        self.store = MODULE.JobStore(self.state_root, max_jobs=20)
        self.downloader = QueueOnlyDownloader(self.store)
        self.token = "t" * 40
        config = SimpleNamespace(
            api_token=self.token,
            download_root=self.download_root,
            state_root=self.state_root,
            web_root=base,
        )
        self.server = MODULE.ApiServer(("127.0.0.1", 0), MODULE.ApiHandler, config, self.store, self.downloader)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/api/v1/jobs"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def submit(self, payload):
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def make_work(self, origin="pixiv"):
        folder = self.download_root / "已下载作品 - 123456789"
        folder.mkdir()
        (folder / "meta.json").write_text(
            json.dumps({"id": "123456789", "title": "已下载作品", "origin": origin}), encoding="utf-8"
        )
        (folder / "123456789.pdf").write_bytes(b"%PDF-test")

    def test_downloaded_work_requires_confirmation_then_force_creates_job(self):
        self.make_work()
        status, result = self.submit({"input": "https://www.pixiv.net/artworks/123456789"})
        self.assertEqual(status, 409)
        self.assertEqual(result["error"], "duplicate_artwork")
        self.assertEqual(result["duplicate"]["kind"], "downloaded")
        self.assertEqual(result["duplicate"]["title"], "已下载作品")
        self.assertEqual(self.store.list(None), [])

        status, result = self.submit({"input": "123456789", "force": True})
        self.assertEqual(status, 202)
        self.assertEqual(result["job"]["artwork_id"], "123456789")
        self.assertEqual(self.downloader.queue.qsize(), 1)

    def test_queued_and_downloading_work_require_confirmation(self):
        existing = self.store.create("123456789", "123456789")
        status, result = self.submit({"input": "https://www.pixiv.net/artworks/123456789"})
        self.assertEqual(status, 409)
        self.assertEqual(result["duplicate"]["kind"], "queued")
        self.assertEqual(result["duplicate"]["job_id"], existing["job_id"])

        self.store.update(existing["job_id"], state="DOWNLOADING")
        status, result = self.submit({"input": "123456789"})
        self.assertEqual(status, 409)
        self.assertEqual(result["duplicate"]["kind"], "downloading")
        status, result = self.submit({"input": "123456789", "force": True})
        self.assertEqual(status, 202)
        self.assertNotEqual(result["job"]["job_id"], existing["job_id"])

    def test_terminal_job_without_downloaded_work_does_not_block(self):
        old = self.store.create("123456789", "123456789")
        self.store.update(old["job_id"], state="FAILED")
        self.assertEqual(self.submit({"input": "123456789"})[0], 202)

    def test_uploaded_pdf_with_same_number_is_not_a_pixiv_duplicate(self):
        self.make_work(origin="upload")
        self.assertEqual(self.submit({"input": "123456789"})[0], 202)

    def test_force_must_be_boolean(self):
        self.assertEqual(self.submit({"input": "123456789", "force": "true"})[0], 400)

    def test_parallel_submissions_create_only_one_unconfirmed_job(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.submit({"input": "123456789"}), range(2)))
        self.assertEqual(sorted(status for status, _ in results), [202, 409])
        self.assertEqual(len(self.store.list(None)), 1)


if __name__ == "__main__":
    unittest.main()
