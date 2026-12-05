import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image


MODULE_PATH = Path(__file__).resolve().parents[1] / "pixiv_downloader.py"
SPEC = importlib.util.spec_from_file_location("pixiv_downloader", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.root = base / "downloads"
        self.state = base / "state"
        self.folder = self.root / "测试漫画 - 123456789"
        self.folder.mkdir(parents=True)
        for index in (10, 0, 2):
            Image.new("RGB", (900, 1200), (20 + index, 30, 40)).save(
                self.folder / f"123456789_p{index}.png"
            )
        (self.folder / "123456789.pdf").write_bytes(b"%PDF-test")
        (self.folder / "meta.json").write_text(
            json.dumps(
                {
                    "id": "123456789",
                    "title": "测试漫画",
                    "userId": "42",
                    "userName": "测试作者",
                    "pageCount": 3,
                    "source": "https://www.pixiv.net/artworks/123456789",
                    "downloadedAt": "2026-09-23T12:00:00Z",
                    "tags": [{"tag": "漫画"}],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.handler = object.__new__(MODULE.ApiHandler)
        self.handler.server = SimpleNamespace(
            config=SimpleNamespace(download_root=self.root, state_root=self.state)
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_work_listing_and_page_order(self):
        works = self.handler._list_works()
        self.assertEqual(len(works), 1)
        work = works[0]
        self.assertEqual(work["title"], "测试漫画")
        self.assertEqual(work["author"], "测试作者")
        self.assertEqual(work["page_count"], 3)
        self.assertEqual(work["tags"], ["漫画"])
        detail = self.handler._work_record(self.folder, include_pages=True)
        self.assertEqual(
            [page["name"] for page in detail["pages"]],
            ["123456789_p0.png", "123456789_p2.png", "123456789_p10.png"],
        )

    def test_identifier_cannot_escape_download_root(self):
        identifier = self.handler._pdf_id("../outside")
        self.assertIsNone(self.handler._work_path(identifier))

    def test_cover_is_cached_as_small_jpeg(self):
        work = self.handler._work_record(self.folder)
        cover = self.handler._cover_path(self.folder, work["id"])
        self.assertTrue(cover.is_file())
        self.assertEqual(cover.suffix, ".jpg")
        with Image.open(cover) as image:
            self.assertLessEqual(image.width, 640)
            self.assertLessEqual(image.height, 800)

    def test_trash_work_hides_it_and_removes_cached_cover(self):
        work = self.handler._work_record(self.folder)
        identifier = work["id"]
        cover = self.handler._cover_path(self.folder, identifier)
        self.assertTrue(cover.is_file())

        trash_name = self.handler._trash_work(self.folder, identifier)
        trashed = self.root / ".trash" / trash_name

        self.assertFalse(self.folder.exists())
        self.assertTrue(trashed.is_dir())
        self.assertFalse(cover.exists())
        self.assertEqual(self.handler._list_works(), [])
        self.assertIsNone(self.handler._work_path(self.handler._pdf_id(f".trash/{trash_name}")))


if __name__ == "__main__":
    unittest.main()
