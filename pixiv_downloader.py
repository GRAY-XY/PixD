#!/usr/bin/env python3

import argparse
import base64
import binascii
import copy
import hashlib
import hmac
import io
import ipaddress
import json
import mimetypes
import os
import queue
import re
import secrets
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from collections import deque
from datetime import datetime, timezone
from functools import lru_cache
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:  # Cover requests fall back to the original first page.
    Image = None
    ImageOps = None


VERSION = "2.17.2"
SESSION_COOKIE = "px_session"
PIXIV_WEB = "https://www.pixiv.net/"
PIXIV_SESSION_CHECK = PIXIV_WEB + "ajax/user/extra"
TAILSCALE_IPV4 = ipaddress.IPv4Network("100.64.0.0/10")
SESSION_SECONDS = 12 * 60 * 60
LOGIN_WINDOW_SECONDS = 10 * 60
LOGIN_MAX_FAILURES = 5
PASSCODE_ITERATIONS = 310_000
TERMINAL_STATES = {"COMPLETED", "FAILED", "CANCELLED"}
ACTIVE_STATES = {"RESOLVING", "DOWNLOADING", "RETRYING", "PACKAGING"}
ID_PATTERN = re.compile(r"(?<!\d)(\d{4,})(?!\d)")
PAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
TRASH_NAME_PATTERN = re.compile(r"^(.+)__deleted_(\d{8}T\d{6}Z)_([0-9a-f]{8})$")
HIDDEN_LIBRARY_DIRS = {".trash", ".incoming"}
LIBRARY_TAG_ID = re.compile(r"[0-9a-f]{32}")
MAX_LIBRARY_TAGS = 100
MAX_UPLOAD_BYTES = 512 * 1024 * 1024
MAX_BACKGROUND_BYTES = 12 * 1024 * 1024
MAX_BACKGROUND_PIXELS = 30_000_000
MIN_FREE_AFTER_UPLOAD = 1024 * 1024 * 1024
LIBRARY_FILE_SUFFIXES = PAGE_SUFFIXES | {".pdf"}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def is_library_file(name):
    return (
        not name.startswith(".")
        and "\\" not in name
        and (
            Path(name).suffix.lower() in LIBRARY_FILE_SUFFIXES
            or name in {"meta.json", "ugoira-meta.json"}
            or re.fullmatch(r"(?:ugoira_\d+\.zip|\d+_p\d+\.[A-Za-z0-9]{1,5})", name) is not None
        )
    )


def atomic_json(path, data, mode=0o640):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.chmod(temp, mode)
    os.replace(temp, path)


def normalize_pixiv_session(value):
    if not isinstance(value, str) or len(value) > 512:
        raise ValueError("无效的 Pixiv 登录会话")
    match = re.fullmatch(r"(?:PHPSESSID=)?([0-9]+_[A-Za-z0-9._~-]{8,240});?", value.strip())
    if not match:
        raise ValueError("无效的 Pixiv 登录会话")
    return f"PHPSESSID={match[1]}"


@lru_cache(maxsize=512)
def pdf_page_count(path, _signature):
    executable = shutil.which("pdfinfo")
    if not executable:
        return None
    result = subprocess.run(
        [executable, str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env={**os.environ, "LC_ALL": "C"}, timeout=8, check=False,
    )
    if result.returncode != 0:
        return None
    match = re.search(rb"^Pages:[ \t]+([0-9]+)[ \t]*\r?$", result.stdout, flags=re.MULTILINE)
    return int(match.group(1)) if match else None


def safe_name(value, fallback="untitled", limit=120):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(value or fallback))
    value = re.sub(r"\s+", " ", value).strip().strip(".")
    return (value or fallback)[:limit]


def parse_artwork_id(value):
    text = str(value or "").strip()
    if text.isdigit() and len(text) >= 4:
        return text
    try:
        parsed = urllib.parse.urlparse(text)
        if parsed.netloc and not parsed.netloc.lower().endswith("pixiv.net"):
            raise ValueError("only pixiv.net artwork links are accepted")
        match = re.search(r"/(?:artworks|i)/(\d+)", parsed.path)
        if match:
            return match.group(1)
        values = urllib.parse.parse_qs(parsed.query)
        if values.get("illust_id") and str(values["illust_id"][0]).isdigit():
            return str(values["illust_id"][0])
    except ValueError:
        raise
    match = ID_PATTERN.search(text)
    if match and "pixiv" in text.lower():
        return match.group(1)
    raise ValueError("enter a Pixiv artwork ID or https://www.pixiv.net/artworks/ID link")


def sanitized_error(error):
    if isinstance(error, PermanentDownloadError):
        return error.code
    if isinstance(error, urllib.error.HTTPError):
        return f"http_{error.code}"
    if isinstance(error, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(error, ssl.SSLError):
        return "tls_error"
    if isinstance(error, urllib.error.URLError):
        reason = error.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return "timeout"
        if isinstance(reason, ssl.SSLError):
            return "tls_error"
        if isinstance(reason, socket.gaierror):
            return "dns_error"
        return "connection_error"
    return "internal_error"


class PermanentDownloadError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class CancelledError(RuntimeError):
    pass


class TagStore:
    def __init__(self, path, legacy_path):
        self.path = Path(path)
        self.lock = threading.RLock()
        legacy_path = Path(legacy_path)
        if self.path.exists():
            self.data = self._load(self.path, version=2, catalog_key="tags")
        elif legacy_path.exists():
            self.data = self._load(legacy_path, version=1, catalog_key="folders")
            atomic_json(self.path, self.data)
        else:
            self.data = {"version": 2, "tags": [], "assignments": {}}

    @staticmethod
    def _load(path, version, catalog_key):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") != version:
            raise ValueError(f"invalid {path.name} catalog version")
        tags, assignments = data.get(catalog_key), data.get("assignments")
        if not isinstance(tags, list) or not isinstance(assignments, dict):
            raise ValueError(f"invalid {path.name} catalog")
        tag_ids = set()
        for tag in tags:
            if not isinstance(tag, dict) or not isinstance(tag.get("id"), str) or not isinstance(tag.get("name"), str):
                raise ValueError(f"invalid entry in {path.name}")
            if not LIBRARY_TAG_ID.fullmatch(tag["id"]) or tag["id"] in tag_ids:
                raise ValueError(f"invalid or duplicate tag ID in {path.name}")
            tag_ids.add(tag["id"])
        converted = {}
        for work_id, value in assignments.items():
            ids = [value] if version == 1 else value
            if not isinstance(ids, list) or any(not isinstance(tag_id, str) or tag_id not in tag_ids for tag_id in ids):
                raise ValueError(f"invalid work assignment in {path.name}")
            if ids:
                converted[work_id] = list(dict.fromkeys(ids))
        return {"version": 2, "tags": tags, "assignments": converted}

    @staticmethod
    def _name(value):
        if not isinstance(value, str):
            raise ValueError("标签名称不能为空")
        name = value.strip()
        if not name or len(name) > 64 or any(ord(char) < 32 for char in name):
            raise ValueError("标签名称需为 1–64 个字符，且不能包含控制字符")
        return name

    def _save(self, previous):
        try:
            atomic_json(self.path, self.data)
        except Exception:
            self.data = previous
            raise

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.data["tags"]), copy.deepcopy(self.data["assignments"])

    def ids_for(self, work_id):
        with self.lock:
            return list(self.data["assignments"].get(work_id, []))

    def reorder(self, tag_ids):
        if not isinstance(tag_ids, list) or any(not isinstance(item, str) or not LIBRARY_TAG_ID.fullmatch(item) for item in tag_ids):
            raise ValueError("标签 ID 列表无效")
        if len(tag_ids) != len(set(tag_ids)):
            raise ValueError("标签 ID 不能重复")
        with self.lock:
            current = {tag["id"]: tag for tag in self.data["tags"]}
            if current.keys() != set(tag_ids):
                return None
            if list(current) != tag_ids:
                previous = self.data.copy()
                self.data["tags"] = [current[tag_id] for tag_id in tag_ids]
                self._save(previous)
            return copy.deepcopy(self.data["tags"])

    def _find(self, tag_id):
        return next((tag for tag in self.data["tags"] if tag["id"] == tag_id), None)

    def _unique(self, name, exclude=None):
        return not any(tag["id"] != exclude and tag["name"].casefold() == name.casefold() for tag in self.data["tags"])

    def create(self, value):
        name = self._name(value)
        with self.lock:
            if len(self.data["tags"]) >= MAX_LIBRARY_TAGS:
                raise ValueError(f"最多创建 {MAX_LIBRARY_TAGS} 个标签")
            if not self._unique(name):
                raise FileExistsError("同名标签已存在")
            previous = copy.deepcopy(self.data)
            tag = {"id": uuid.uuid4().hex, "name": name, "created_at": utc_now()}
            self.data["tags"].append(tag)
            self._save(previous)
            return dict(tag)

    def rename(self, tag_id, value):
        name = self._name(value)
        with self.lock:
            tag = self._find(tag_id)
            if tag is None:
                raise KeyError("tag_not_found")
            if not self._unique(name, tag_id):
                raise FileExistsError("同名标签已存在")
            previous = copy.deepcopy(self.data)
            tag["name"] = name
            self._save(previous)
            return dict(tag)

    def delete(self, tag_id):
        with self.lock:
            tag = self._find(tag_id)
            if tag is None:
                raise KeyError("tag_not_found")
            previous = copy.deepcopy(self.data)
            self.data["tags"].remove(tag)
            assignments = self.data["assignments"]
            for work_id, ids in list(assignments.items()):
                if tag_id in ids:
                    remaining = [item for item in ids if item != tag_id]
                    if remaining:
                        assignments[work_id] = remaining
                    else:
                        del assignments[work_id]
            self._save(previous)

    def assign(self, work_id, tag_ids):
        if not isinstance(tag_ids, list) or any(not isinstance(item, str) or not LIBRARY_TAG_ID.fullmatch(item) for item in tag_ids):
            raise ValueError("标签 ID 列表无效")
        tag_ids = list(dict.fromkeys(tag_ids))
        with self.lock:
            known = {tag["id"] for tag in self.data["tags"]}
            if not known.issuperset(tag_ids):
                raise KeyError("tag_not_found")
            assignments = self.data["assignments"]
            if assignments.get(work_id, []) == tag_ids:
                return tag_ids
            previous = copy.deepcopy(self.data)
            if tag_ids:
                assignments[work_id] = tag_ids
            else:
                assignments.pop(work_id, None)
            self._save(previous)
            return tag_ids.copy()

    def add(self, work_id, tag_id):
        with self.lock:
            return self.assign(work_id, [*self.ids_for(work_id), tag_id])

    def assign_folder(self, work_id, folder_id):
        with self.lock:
            primary = [folder_id] if folder_id is not None else []
            return self.assign(work_id, primary + self.ids_for(work_id)[1:])


class Config:
    def __init__(self, path):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.path = str(path)
        self.bind_host = os.getenv("PIXIVDL_BIND", raw.get("bind_host", "0.0.0.0"))
        self.bind_port = int(os.getenv("PIXIVDL_PORT", raw.get("bind_port", 8766)))
        self.download_root = Path(raw.get("download_root", "/srv/pixiv-downloader/downloads")).resolve()
        self.state_root = Path(raw.get("state_root", "/var/lib/pixiv-downloader")).resolve()
        self.cookie_file = Path(raw.get("cookie_file", "/etc/pixiv-downloader/cookie.txt"))
        credentials_dir = os.getenv("STATE_DIRECTORY") or str(self.state_root / "credentials")
        self.pixiv_session_file = Path(raw.get("pixiv_session_file", str(Path(credentials_dir) / "pixiv-session.json"))).resolve()
        self.pixiv_login_socket = os.getenv("PIXIV_LOGIN_SOCKET", "/run/pixiv-downloader-login.sock")
        self.api_token_file = Path(raw.get("api_token_file", "/etc/pixiv-downloader/api-token"))
        self.console_auth_file = Path(raw.get("console_auth_file", "/etc/pixiv-downloader/console-auth.json"))
        self.proxy_url = raw.get("proxy_url", "http://127.0.0.1:7890")
        self.proxy_state_url = raw.get("proxy_state_url", "http://127.0.0.1:8765/api/v1/status")
        self.controller_url = raw.get("controller_url", "http://127.0.0.1:9090").rstrip("/")
        self.controller_secret = os.getenv("MIHOMO_CONTROLLER_SECRET", "")
        self.health_url = raw.get("health_url", "https://www.pixiv.net/")
        self.max_attempts = max(1, min(5, int(raw.get("max_attempts", 5))))
        self.request_timeout = max(5, int(raw.get("request_timeout_seconds", 30)))
        self.retry_delays = [max(1, int(x)) for x in raw.get("retry_delays_seconds", [2, 5, 10, 15])]
        self.max_jobs = max(20, int(raw.get("max_jobs", 500)))
        self.web_root = Path(raw.get("web_root", "/opt/pixiv-downloader/web")).resolve()
        self.cookie = self.cookie_file.read_text(encoding="utf-8").strip() if self.cookie_file.is_file() else ""
        self.api_token = self.api_token_file.read_text(encoding="utf-8").strip()
        self.console_auth = {}
        if self.console_auth_file.is_file():
            self.console_auth = json.loads(self.console_auth_file.read_text(encoding="utf-8"))
        if len(self.api_token) < 32:
            raise RuntimeError("API token is missing or too short")


def verify_console_credentials(config, username, password):
    record = config.console_auth
    try:
        if not record or not hmac.compare_digest(str(username), str(record["username"])):
            return False
        salt = bytes.fromhex(record["salt_hex"])
        iterations = int(record["iterations"])
        expected = bytes.fromhex(record["password_hash_hex"])
        supplied = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt, iterations)
        return hmac.compare_digest(supplied, expected)
    except (KeyError, TypeError, ValueError):
        return False


def verify_console_passcode(config, passcode):
    if not isinstance(passcode, str) or re.fullmatch(r"[a-z]{4}", passcode) is None:
        return False
    record = config.console_auth
    try:
        salt = bytes.fromhex(record["passcode_salt_hex"])
        iterations = int(record["passcode_iterations"])
        expected = bytes.fromhex(record["passcode_hash_hex"])
        supplied = hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(supplied, expected)
    except (KeyError, TypeError, ValueError):
        return False


class JobStore:
    def __init__(self, root, max_jobs):
        self.root = Path(root)
        self.jobs_dir = self.root / "jobs"
        self.max_jobs = max_jobs
        self.lock = threading.RLock()
        self.jobs = {}
        self.cancelled = set()
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._load()

    def _load(self):
        for path in sorted(self.jobs_dir.glob("*.json")):
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
                if job.get("state") in ACTIVE_STATES:
                    job["state"] = "FAILED"
                    job["error"] = {"code": "service_restarted", "message": "service restarted during download"}
                    job["finished_at"] = utc_now()
                    self._save(job)
                self.jobs[job["job_id"]] = job
            except (OSError, ValueError, KeyError):
                continue

    def _save(self, job):
        atomic_json(self.jobs_dir / f"{job['job_id']}.json", job)

    def create(self, artwork_input, artwork_id):
        now = utc_now()
        job = {
            "job_id": uuid.uuid4().hex,
            "input": artwork_input,
            "artwork_id": artwork_id,
            "source_url": f"https://www.pixiv.net/artworks/{artwork_id}",
            "state": "QUEUED",
            "created_at": now,
            "updated_at": now,
            "started_at": None,
            "finished_at": None,
            "title": None,
            "artist": None,
            "page_count": None,
            "quality": None,
            "progress": {"current": 0, "total": 0, "bytes_downloaded": 0},
            "network": {"attempt": 0, "max_attempts": 5, "active_slot": None, "active_region": None},
            "attempts": [],
            "output_directory": None,
            "files": [],
            "pdf": None,
            "error": None,
        }
        with self.lock:
            self.jobs[job["job_id"]] = job
            self._save(job)
            self._prune()
            return json.loads(json.dumps(job))

    def _prune(self):
        if len(self.jobs) <= self.max_jobs:
            return
        terminal = sorted(
            (job for job in self.jobs.values() if job.get("state") in TERMINAL_STATES),
            key=lambda item: item.get("created_at", ""),
        )
        for job in terminal[: max(0, len(self.jobs) - self.max_jobs)]:
            self.jobs.pop(job["job_id"], None)
            try:
                (self.jobs_dir / f"{job['job_id']}.json").unlink()
            except FileNotFoundError:
                pass

    def update(self, job_id, **values):
        with self.lock:
            job = self.jobs[job_id]
            job.update(values)
            job["updated_at"] = utc_now()
            self._save(job)
            return json.loads(json.dumps(job))

    def mutate(self, job_id, callback):
        with self.lock:
            job = self.jobs[job_id]
            callback(job)
            job["updated_at"] = utc_now()
            self._save(job)
            return json.loads(json.dumps(job))

    def get(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            return json.loads(json.dumps(job)) if job else None

    def list(self, limit=50):
        with self.lock:
            jobs = sorted(self.jobs.values(), key=lambda item: item.get("created_at", ""), reverse=True)
            return json.loads(json.dumps(jobs if limit is None else jobs[:limit]))

    def request_cancel(self, job_id):
        with self.lock:
            if job_id not in self.jobs:
                return None
            job = self.jobs[job_id]
            if job["state"] in TERMINAL_STATES:
                return json.loads(json.dumps(job))
            self.cancelled.add(job_id)
            if job["state"] == "QUEUED":
                job["state"] = "CANCELLED"
                job["finished_at"] = utc_now()
                job["error"] = {"code": "cancelled", "message": "cancelled before download started"}
                job["updated_at"] = utc_now()
                self._save(job)
            return json.loads(json.dumps(job))

    def check_cancelled(self, job_id):
        with self.lock:
            if job_id in self.cancelled:
                raise CancelledError("job cancelled")


class Downloader:
    def __init__(self, config, store):
        self.config = config
        self.store = store
        self.queue = queue.Queue()
        self.worker = threading.Thread(target=self._worker_loop, name="pixiv-download-worker", daemon=True)
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": config.proxy_url, "https": config.proxy_url})
        )
        self.direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.headers = {
            "Referer": PIXIV_WEB,
            "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 PixivDownloader/2.0",
            "Accept": "application/json,text/html,*/*",
        }
        self.pixiv_session_lock = threading.Lock()
        self.pixiv_cookie, state = self._load_pixiv_session()
        self.auth_status = {"configured": bool(self.pixiv_cookie), "state": state, "checked_at": None}
        config.download_root.mkdir(parents=True, exist_ok=True)
        for job in reversed(store.list(limit=config.max_jobs)):
            if job.get("state") == "QUEUED":
                self.queue.put(job["job_id"])
        self.worker.start()

    def _load_pixiv_session(self):
        try:
            record = json.loads(self.config.pixiv_session_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return self.config.cookie, "unknown" if self.config.cookie else "missing"
        except (OSError, ValueError):
            return "", "invalid"
        if not isinstance(record, dict) or record.get("version") != 1:
            return "", "invalid"
        cookie = record.get("cookie")
        if cookie == "":
            return "", "missing"
        try:
            return normalize_pixiv_session(cookie), "unknown"
        except ValueError:
            return "", "invalid"

    def verify_pixiv_session(self, cookie):
        request = urllib.request.Request(PIXIV_SESSION_CHECK, headers={**self.headers, "Accept": "application/json"})
        request.add_unredirected_header("Cookie", cookie)
        try:
            with self.opener.open(request, timeout=min(self.config.request_timeout, 12)) as response:
                if response.geturl() != PIXIV_SESSION_CHECK:
                    return False
                raw = response.read(131073)
                if len(raw) > 131072:
                    raise ValueError("unexpected Pixiv session response size")
                payload = json.loads(raw)
        except urllib.error.HTTPError as error:
            with error:
                if error.code == 401 and error.geturl() == PIXIV_SESSION_CHECK:
                    return False
                if (
                    error.code in {400, 403} and error.geturl() == PIXIV_SESSION_CHECK
                    and error.headers.get_content_type() == "application/json"
                ):
                    payload = json.loads(error.read(131073))
                    if isinstance(payload, dict) and payload.get("error") is True and payload.get("body") == []:
                        return False
            raise
        if not isinstance(payload, dict) or not isinstance(payload.get("error"), bool):
            raise ValueError("unexpected Pixiv session response")
        return payload["error"] is False and isinstance(payload.get("body"), dict) and bool(payload["body"])

    def save_pixiv_session(self, cookie):
        with self.pixiv_session_lock:
            path = self.config.pixiv_session_file
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            atomic_json(path, {"version": 1, "cookie": cookie}, mode=0o600)
            self.pixiv_cookie = cookie
            self.auth_status = {
                "configured": bool(cookie),
                "state": "valid" if cookie else "missing",
                "checked_at": utc_now() if cookie else None,
            }
            return dict(self.auth_status)

    def _note_pixiv_auth(self, cookie, state):
        if not cookie:
            return
        with self.pixiv_session_lock:
            if cookie == self.pixiv_cookie:
                self.auth_status = {"configured": True, "state": state, "checked_at": utc_now()}

    def refresh_pixiv_auth(self):
        with self.pixiv_session_lock:
            cookie = self.pixiv_cookie
        if cookie:
            valid = self.verify_pixiv_session(cookie)
            self._note_pixiv_auth(cookie, "valid" if valid else "invalid")
        return dict(self.auth_status)

    def enqueue(self, artwork_input):
        artwork_id = parse_artwork_id(artwork_input)
        job = self.store.create(str(artwork_input).strip(), artwork_id)
        self.queue.put(job["job_id"])
        return job

    def _proxy_state(self):
        try:
            with self.direct_opener.open(self.config.proxy_state_url, timeout=3) as response:
                data = json.load(response)
            proxy = data.get("proxy", {})
            return {
                "state": data.get("state"),
                "active_slot": proxy.get("active_slot"),
                "active_region": proxy.get("active_region"),
                "available_slots": proxy.get("available_slots"),
                "total_slots": proxy.get("total_slots"),
            }
        except Exception:
            return {"state": "UNKNOWN", "active_slot": None, "active_region": None}

    def _controller_get(self, path):
        if not self.config.controller_secret:
            return None
        request = urllib.request.Request(
            self.config.controller_url + path,
            headers={
                "Authorization": f"Bearer {self.config.controller_secret}",
                "User-Agent": f"pixiv-downloader/{VERSION}",
            },
        )
        with self.direct_opener.open(request, timeout=10) as response:
            return json.load(response)

    def _force_fallback_recheck(self):
        try:
            groups = self._controller_get("/group") or {}
            candidates = [item for item in groups.get("proxies", []) if str(item.get("type", "")).lower() == "fallback"]
            if not candidates:
                return False
            group = next((item for item in candidates if len(item.get("all", [])) == 5), candidates[0])
            name = urllib.parse.quote(str(group.get("name", "")), safe="")
            query = urllib.parse.urlencode({"url": self.config.health_url, "timeout": 5000, "expected": "200-299"})
            self._controller_get(f"/group/{name}/delay?{query}")
            return True
        except Exception:
            return False

    def _record_attempt(self, job_id, attempt, error_code=None):
        proxy = self._proxy_state()

        def mutate(job):
            job["network"] = {
                "attempt": attempt,
                "max_attempts": self.config.max_attempts,
                "active_slot": proxy.get("active_slot"),
                "active_region": proxy.get("active_region"),
            }
            if error_code:
                job["attempts"].append(
                    {
                        "at": utc_now(),
                        "attempt": attempt,
                        "error": error_code,
                        "active_slot": proxy.get("active_slot"),
                        "active_region": proxy.get("active_region"),
                    }
                )

        self.store.mutate(job_id, mutate)

    def _open_url(self, url, headers, cookie):
        request = urllib.request.Request(url, headers=headers)
        if cookie:
            request.add_unredirected_header("Cookie", cookie)
        try:
            return self.opener.open(request, timeout=self.config.request_timeout), bool(cookie)
        except urllib.error.HTTPError as error:
            if error.code not in {401, 403} or not cookie:
                raise
            self._note_pixiv_auth(cookie, "invalid")
            error.close()
            anonymous = urllib.request.Request(url, headers=headers)
            return self.opener.open(anonymous, timeout=self.config.request_timeout), False

    def _request(self, job_id, url, want="json", destination=None):
        last_error = None
        for attempt in range(1, self.config.max_attempts + 1):
            self.store.check_cancelled(job_id)
            self._record_attempt(job_id, attempt)
            request_headers = dict(self.headers)
            destination_url = urllib.parse.urlsplit(url)
            host = (destination_url.hostname or "").lower()
            cookie = self.pixiv_cookie if destination_url.scheme == "https" and destination_url.netloc.lower() in {"www.pixiv.net", "www.pixiv.net:443"} else ""
            if host == "i.pximg.net":
                request_headers["Referer"] = f"https://www.pixiv.net/artworks/{self.store.get(job_id)['artwork_id']}"
            temp_path = None
            try:
                response, credential_used = self._open_url(url, request_headers, cookie)
                with response:
                    if want == "json":
                        payload = json.load(response)
                        if payload.get("error"):
                            message = str(payload.get("message") or "Pixiv API returned an error")
                            lower = message.lower()
                            code = "pixiv_access_denied" if "permission" in lower or "login" in lower else "pixiv_api_error"
                            raise PermanentDownloadError(code, message)
                        body = payload.get("body")
                        if credential_used and response.geturl() == url and isinstance(body, dict):
                            urls = body.get("urls") or {}
                            if body.get("originalSrc") or urls.get("original") or urls.get("regular"):
                                self._note_pixiv_auth(cookie, "valid")
                        return payload
                    if want == "file":
                        destination = Path(destination)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        temp_path = destination.with_suffix(destination.suffix + ".part")
                        if temp_path.exists():
                            temp_path.unlink()
                        expected = response.headers.get("Content-Length")
                        expected = int(expected) if expected and expected.isdigit() else None
                        written = 0
                        with temp_path.open("wb") as handle:
                            while True:
                                self.store.check_cancelled(job_id)
                                chunk = response.read(1024 * 1024)
                                if not chunk:
                                    break
                                handle.write(chunk)
                                written += len(chunk)
                                self.store.mutate(
                                    job_id,
                                    lambda job, count=len(chunk): job["progress"].update(
                                        bytes_downloaded=job["progress"].get("bytes_downloaded", 0) + count
                                    ),
                                )
                        if expected is not None and written != expected:
                            raise OSError(f"incomplete response: expected {expected}, received {written}")
                        if written == 0:
                            raise OSError("empty response")
                        os.replace(temp_path, destination)
                        return {"bytes": written, "content_type": response.headers.get("Content-Type")}
                    raise RuntimeError("unsupported response type")
            except urllib.error.HTTPError as error:
                if temp_path and temp_path.exists():
                    temp_path.unlink()
                if error.code in {400, 401, 403, 404, 410}:
                    code = "not_found" if error.code in {404, 410} else "pixiv_access_denied"
                    raise PermanentDownloadError(code, f"Pixiv returned HTTP {error.code}") from error
                last_error = error
            except PermanentDownloadError:
                if temp_path and temp_path.exists():
                    temp_path.unlink()
                raise
            except CancelledError:
                if temp_path and temp_path.exists():
                    temp_path.unlink()
                raise
            except Exception as error:
                if temp_path and temp_path.exists():
                    temp_path.unlink()
                last_error = error

            error_code = sanitized_error(last_error)
            self._record_attempt(job_id, attempt, error_code)
            if attempt >= self.config.max_attempts:
                break
            self.store.update(job_id, state="RETRYING")
            self._force_fallback_recheck()
            delay = self.config.retry_delays[min(attempt - 1, len(self.config.retry_delays) - 1)]
            deadline = time.monotonic() + delay
            while time.monotonic() < deadline:
                self.store.check_cancelled(job_id)
                time.sleep(min(0.5, deadline - time.monotonic()))
            self.store.update(job_id, state="DOWNLOADING" if want == "file" else "RESOLVING")
        raise RuntimeError(f"all {self.config.max_attempts} proxy attempts failed: {sanitized_error(last_error)}")

    def _json(self, job_id, url):
        return self._request(job_id, url, want="json").get("body")

    @staticmethod
    def _extension(url, fallback="jpg"):
        suffix = Path(urllib.parse.urlparse(url).path).suffix.lower().lstrip(".")
        return suffix if suffix and len(suffix) <= 5 else fallback

    def _download_artwork(self, job_id):
        job = self.store.get(job_id)
        artwork_id = job["artwork_id"]
        self.store.update(job_id, state="RESOLVING", started_at=utc_now(), error=None)
        body = self._json(job_id, f"https://www.pixiv.net/ajax/illust/{artwork_id}?time={int(time.time() * 1000)}")
        if not isinstance(body, dict):
            raise PermanentDownloadError("invalid_metadata", "Pixiv artwork metadata is missing")

        title = str(body.get("title") or artwork_id)
        artist = str(body.get("userName") or "unknown")
        page_count = max(1, int(body.get("pageCount") or 1))
        folder = self.config.download_root / safe_name(f"{title} - {artwork_id}", artwork_id)
        folder.mkdir(parents=True, exist_ok=True)
        self.store.update(
            job_id,
            state="DOWNLOADING",
            title=title,
            artist=artist,
            page_count=page_count,
            output_directory=str(folder),
            progress={"current": 0, "total": page_count, "bytes_downloaded": 0},
        )

        files = []
        illust_type = int(body.get("illustType") or 0)
        if illust_type == 2:
            ugoira = self._json(job_id, f"https://www.pixiv.net/ajax/illust/{artwork_id}/ugoira_meta")
            if not isinstance(ugoira, dict) or not ugoira.get("originalSrc"):
                raise PermanentDownloadError("invalid_ugoira_metadata", "ugoira source is missing")
            target = folder / f"ugoira_{artwork_id}.zip"
            result = self._download_one(job_id, ugoira["originalSrc"], target)
            files.append(result)
            atomic_json(
                folder / "ugoira-meta.json",
                {"frames": ugoira.get("frames", []), "mimeType": ugoira.get("mime_type"), "src": ugoira.get("originalSrc")},
            )
            page_count = 1
        else:
            artwork_urls = body.get("urls") or {}
            selected_url = artwork_urls.get("original") or artwork_urls.get("regular")
            quality = "original" if artwork_urls.get("original") else "regular"
            urls = []
            if selected_url:
                urls = [re.sub(r"_p0(?=[_.])", f"_p{i}", selected_url) for i in range(page_count)]
            if not urls:
                if self.auth_status.get("state") in {"invalid", "missing"}:
                    raise PermanentDownloadError(
                        "pixiv_cookie_required",
                        "Pixiv login cookie is missing or expired; update PHPSESSID before downloading",
                    )
                raise PermanentDownloadError("image_url_missing", "Pixiv did not return a downloadable image URL")
            page_count = len(urls)
            self.store.update(job_id, quality=quality)
            self.store.mutate(job_id, lambda item: item["progress"].update(total=page_count))
            for index, url in enumerate(urls):
                self.store.check_cancelled(job_id)
                extension = self._extension(url)
                target = folder / f"{artwork_id}_p{index}.{extension}"
                result = self._download_one(job_id, url, target)
                files.append(result)
                self.store.mutate(job_id, lambda item, current=index + 1: item["progress"].update(current=current))

        metadata = {
            "id": artwork_id,
            "title": title,
            "userId": body.get("userId"),
            "userName": artist,
            "pageCount": page_count,
            "illustType": body.get("illustType"),
            "xRestrict": body.get("xRestrict"),
            "aiType": body.get("aiType"),
            "createDate": body.get("createDate"),
            "uploadDate": body.get("uploadDate"),
            "source": f"https://www.pixiv.net/artworks/{artwork_id}",
            "quality": self.store.get(job_id).get("quality") or "original",
            "downloadedAt": utc_now(),
            "tags": [
                {"tag": item.get("tag"), "translation": (item.get("translation") or {}).get("en")}
                for item in ((body.get("tags") or {}).get("tags") or [])
            ],
        }
        atomic_json(folder / "meta.json", metadata)
        return files, folder, illust_type

    def _create_pdf(self, job_id, folder, files, illust_type):
        if illust_type == 2:
            raise PermanentDownloadError("ugoira_pdf_unsupported", "ugoira ZIP cannot be packaged as a static PDF")
        image_paths = [folder / item["name"] for item in files]
        if not image_paths or any(not path.is_file() or path.stat().st_size == 0 for path in image_paths):
            raise PermanentDownloadError("pdf_source_missing", "one or more downloaded image pages are missing")
        self.store.update(job_id, state="PACKAGING")
        try:
            import img2pdf
        except ImportError as error:
            raise RuntimeError("python3-img2pdf is not installed") from error

        artwork_id = self.store.get(job_id)["artwork_id"]
        pdf_path = folder / f"{artwork_id}.pdf"
        temp_path = pdf_path.with_suffix(".pdf.part")
        try:
            with temp_path.open("wb") as handle:
                handle.write(img2pdf.convert([str(path) for path in image_paths]))
            if temp_path.stat().st_size == 0:
                raise RuntimeError("generated PDF is empty")
            verify = subprocess.run(
                ["/usr/bin/pdfinfo", str(temp_path)],
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
            )
            match = re.search(r"^Pages:\s+(\d+)\s*$", verify.stdout, flags=re.MULTILINE)
            pages = int(match.group(1)) if match else 0
            if pages != len(image_paths):
                raise RuntimeError(f"PDF page verification failed: expected {len(image_paths)}, got {pages}")
            os.replace(temp_path, pdf_path)
        finally:
            if temp_path.exists():
                temp_path.unlink()

        digest = hashlib.sha256()
        with pdf_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        relative = pdf_path.relative_to(self.config.download_root).as_posix()
        return {
            "name": pdf_path.name,
            "relative_path": relative,
            "bytes": pdf_path.stat().st_size,
            "pages": pages,
            "sha256": digest.hexdigest(),
        }

    def _download_one(self, job_id, url, target):
        if target.exists() and target.stat().st_size > 0:
            return {"name": target.name, "bytes": target.stat().st_size, "status": "skipped"}
        result = self._request(job_id, url, want="file", destination=target)
        return {"name": target.name, "bytes": result["bytes"], "status": "downloaded"}

    def _worker_loop(self):
        while True:
            job_id = self.queue.get()
            try:
                job = self.store.get(job_id)
                if not job or job.get("state") == "CANCELLED":
                    continue
                files, folder, illust_type = self._download_artwork(job_id)
                pdf = self._create_pdf(job_id, folder, files, illust_type)
                self.store.update(
                    job_id,
                    state="COMPLETED",
                    finished_at=utc_now(),
                    files=files,
                    pdf=pdf,
                    output_directory=str(folder),
                    error=None,
                )
            except CancelledError:
                self.store.update(
                    job_id,
                    state="CANCELLED",
                    finished_at=utc_now(),
                    error={"code": "cancelled", "message": "download cancelled"},
                )
            except PermanentDownloadError as error:
                self.store.update(
                    job_id,
                    state="FAILED",
                    finished_at=utc_now(),
                    error={"code": error.code, "message": str(error)},
                )
            except Exception as error:
                self.store.update(
                    job_id,
                    state="FAILED",
                    finished_at=utc_now(),
                    error={"code": sanitized_error(error), "message": str(error)[:300]},
                )
            finally:
                self.queue.task_done()


class ChunkedDownload:
    def __init__(self, output):
        self.output = output

    def write(self, data):
        if data:
            self.output.write(f"{len(data):X}\r\n".encode("ascii"))
            self.output.write(data)
            self.output.write(b"\r\n")
        return len(data)

    def flush(self):
        self.output.flush()

    def finish(self):
        self.output.write(b"0\r\n\r\n")
        self.flush()


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "PixivDownloader/2.11"

    def log_message(self, fmt, *args):
        sys.stderr.write(f"{self.address_string()} - {fmt % args}\n")

    def log_request(self, code="-", size="-"):
        path = self.path.partition("?")[0]
        if code == 200 and path in {"/api/v1/pixiv-login/poll", "/api/v1/pixiv-login/input"}:
            return
        super().log_request(code, size)

    def _private_client(self):
        try:
            address = ipaddress.ip_address(self.client_address[0])
            return address.is_private or address.is_loopback
        except ValueError:
            return False

    def _headers(self, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-API-Key, X-Requested-With")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Expose-Headers", "Content-Disposition, Content-Length")

    def _static(self, path, content_type):
        if not path.is_file():
            self._json(404, {"error": "not_found"})
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; frame-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(body)

    def _background_path(self):
        return self.server.config.state_root / "site-background.jpg"

    def _send_background(self):
        with self.server.appearance_lock:
            try:
                body = self._background_path().read_bytes()
            except FileNotFoundError:
                self._json(404, {"error": "background_not_set"})
                return
            except OSError:
                self._json(500, {"error": "background_read_failed"})
                return
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _upload_background(self):
        if Image is None or ImageOps is None:
            self._json(503, {"error": "image_support_unavailable", "message": "服务器缺少图片处理组件"})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() not in {
            "image/jpeg", "image/png", "image/webp"
        }:
            self._json(415, {"error": "invalid_content_type", "message": "请选择 JPG、PNG 或 WebP 图片"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._json(411, {"error": "content_length_required", "message": "上传请求需要文件长度"})
            return
        if length < 1 or length > MAX_BACKGROUND_BYTES:
            self._json(413, {"error": "invalid_background_size", "message": "背景图片须小于 12 MB"})
            return
        previous_timeout = self.connection.gettimeout()
        try:
            self.connection.settimeout(60)
            data = self.rfile.read(length)
            if len(data) != length:
                self._json(400, {"error": "upload_interrupted", "message": "图片上传中断"})
                return
            try:
                with Image.open(io.BytesIO(data)) as source:
                    if source.format not in {"JPEG", "PNG", "WEBP"}:
                        raise ValueError("unsupported image format")
                    if source.width * source.height > MAX_BACKGROUND_PIXELS:
                        raise ValueError("image too large")
                    image = ImageOps.exif_transpose(source)
                    image.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
                    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
                        image = image.convert("RGBA")
                        flattened = Image.new("RGB", image.size, (12, 18, 26))
                        flattened.paste(image, mask=image.getchannel("A"))
                        image = flattened
                    else:
                        image = image.convert("RGB")
                    output = io.BytesIO()
                    image.save(output, format="JPEG", quality=87, optimize=True, progressive=True)
            except (ValueError, OSError, Image.DecompressionBombError):
                self._json(400, {"error": "invalid_background", "message": "无法读取图片，请使用小于 12 MB 的 JPG、PNG 或 WebP"})
                return
            path = self._background_path()
            temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with temporary.open("xb") as handle:
                    handle.write(output.getvalue())
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temporary, 0o640)
                with self.server.appearance_lock:
                    os.replace(temporary, path)
            except OSError:
                self._json(500, {"error": "background_save_failed", "message": "背景保存失败，请检查 RP4 存储空间"})
                return
            finally:
                temporary.unlink(missing_ok=True)
            self._json(200, {"ok": True, "custom_background": True})
        except socket.timeout:
            self._json(408, {"error": "upload_timeout", "message": "图片上传超时"})
        finally:
            self.connection.settimeout(previous_timeout)

    @staticmethod
    def _pdf_id(relative_path):
        return base64.urlsafe_b64encode(relative_path.encode("utf-8")).decode("ascii").rstrip("=")

    @staticmethod
    def _decode_id(identifier):
        padded = identifier + "=" * (-len(identifier) % 4)
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")

    def _pdf_path(self, identifier):
        try:
            relative = self._decode_id(identifier)
            if HIDDEN_LIBRARY_DIRS.intersection(Path(relative).parts):
                return None
            candidate = (self.server.config.download_root / relative).resolve()
            root = self.server.config.download_root.resolve()
            if candidate.suffix.lower() != ".pdf" or root not in candidate.parents:
                return None
            return candidate
        except (ValueError, UnicodeDecodeError, binascii.Error):
            return None

    def _work_path(self, identifier):
        try:
            relative = self._decode_id(identifier)
            if HIDDEN_LIBRARY_DIRS.intersection(Path(relative).parts):
                return None
            candidate = (self.server.config.download_root / relative).resolve()
            root = self.server.config.download_root.resolve()
            if not candidate.is_dir() or root not in candidate.parents:
                return None
            return candidate
        except (ValueError, UnicodeDecodeError, binascii.Error, OSError):
            return None

    @staticmethod
    def _page_sort_key(path):
        match = re.search(r"_p(\d+)$", path.stem, flags=re.IGNORECASE)
        if match:
            return (0, int(match.group(1)), path.name.lower())
        return (1, path.name.lower())

    def _work_pages(self, folder):
        try:
            folder = folder.resolve()
            pages = []
            for path in folder.iterdir():
                if not path.is_file() or path.suffix.lower() not in PAGE_SUFFIXES:
                    continue
                resolved = path.resolve()
                if resolved.parent == folder:
                    pages.append(resolved)
        except OSError:
            return []
        return sorted(pages, key=self._page_sort_key)

    @staticmethod
    def _work_pdf(folder):
        try:
            folder = folder.resolve()
            for path in sorted(folder.glob("*.pdf")):
                resolved = path.resolve()
                if resolved.is_file() and resolved.parent == folder:
                    return resolved
        except OSError:
            pass
        return None

    def _work_record(self, folder, include_pages=False):
        root = self.server.config.download_root.resolve()
        try:
            folder = folder.resolve()
            if root not in folder.parents or not folder.is_dir():
                return None
            relative = folder.relative_to(root).as_posix()
            if HIDDEN_LIBRARY_DIRS.intersection(Path(relative).parts):
                return None
            identifier = self._pdf_id(relative)
            metadata = {}
            metadata_path = folder / "meta.json"
            if metadata_path.is_file():
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            pages = self._work_pages(folder)
            pdf = self._work_pdf(folder)
            if not pages and not pdf:
                return None

            artwork_id = str(metadata.get("id") or "")
            if not artwork_id:
                match = re.search(r"(\d{4,})$", folder.name)
                artwork_id = match.group(1) if match else ""
            fallback_title = re.sub(r"\s+-\s+\d{4,}$", "", folder.name).strip() or folder.name
            title = str(metadata.get("title") or fallback_title)
            author = str(metadata.get("userName") or "未知作者")
            modified_source = pdf or (pages[0] if pages else metadata_path)
            stat = modified_source.stat()
            tags = []
            for item in metadata.get("tags") or []:
                value = item.get("tag") if isinstance(item, dict) else item
                if value:
                    tags.append(str(value))

            record = {
                "id": identifier,
                "artwork_id": artwork_id,
                "title": title,
                "author": author,
                "author_id": str(metadata.get("userId") or ""),
                "origin": str(metadata.get("origin") or "pixiv"),
                "page_count": len(pages) or int(metadata.get("pageCount") or 0),
                "cover_url": f"/api/v1/works/{identifier}/cover" if pages or pdf else None,
                "source_url": str(metadata.get("source") or (f"https://www.pixiv.net/artworks/{artwork_id}" if artwork_id else "")),
                "downloaded_at": metadata.get("downloadedAt"),
                "created_at": metadata.get("createDate"),
                "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc)
                .isoformat(timespec="seconds")
                .replace("+00:00", "Z"),
                "tags": tags,
                "pdf": None,
            }
            if pdf and pdf.is_file():
                record["pdf"] = {
                    "name": pdf.name,
                    "bytes": pdf.stat().st_size,
                    "url": f"/api/v1/works/{identifier}/pdf",
                    "download_url": f"/api/v1/works/{identifier}/pdf?download=1",
                }
            if include_pages:
                record["pages"] = [
                    {
                        "index": index,
                        "name": path.name,
                        "url": f"/api/v1/works/{identifier}/pages/{index}",
                    }
                    for index, path in enumerate(pages)
                ]
            return record
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None

    @staticmethod
    def _work_storage_bytes(folder):
        total = 0
        with os.scandir(folder) as entries:
            for entry in entries:
                if not is_library_file(entry.name):
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(info.st_mode):
                    total += info.st_size
        return total

    def _list_works(self, include_storage=False):
        root = self.server.config.download_root.resolve()
        folders = {path.parent.resolve() for path in root.rglob("meta.json")}
        folders.update(path.parent.resolve() for path in root.rglob("*.pdf"))
        items = []
        for folder in folders:
            try:
                if HIDDEN_LIBRARY_DIRS.intersection(folder.relative_to(root).parts):
                    continue
            except ValueError:
                continue
            record = self._work_record(folder)
            if record:
                if include_storage:
                    try:
                        record["storage_bytes"] = self._work_storage_bytes(folder)
                    except OSError:
                        record["storage_bytes"] = None
                items.append(record)
        return sorted(items, key=lambda item: item["downloaded_at"] or item["modified_at"], reverse=True)

    def _download_conflict(self, artwork_id):
        for job in self.server.store.list(None):
            if str(job.get("artwork_id") or "") != artwork_id:
                continue
            state = job.get("state")
            if state in ACTIVE_STATES or state == "QUEUED":
                return {
                    "kind": "queued" if state == "QUEUED" else "downloading",
                    "artwork_id": artwork_id,
                    "title": job.get("title") or "",
                    "state": state,
                    "job_id": job.get("job_id"),
                }
        with self.server.library_lock:
            for work in self._list_works():
                if work["artwork_id"] == artwork_id and work["origin"] != "upload":
                    return {
                        "kind": "downloaded",
                        "artwork_id": artwork_id,
                        "title": work["title"],
                    }
        return None

    def _cover_cache_path(self, identifier, pdf=False):
        key = identifier + (":pdf" if pdf else "")
        cache_name = hashlib.sha256(key.encode("ascii")).hexdigest()[:32] + ".jpg"
        return self.server.config.state_root / "covers" / cache_name

    def _cover_path(self, folder, identifier):
        pages = self._work_pages(folder)
        if not pages:
            pdf = self._work_pdf(folder)
            return self._pdf_cover_path(pdf, identifier) if pdf else None
        source = pages[0]
        if Image is None:
            return source
        cached = self._cover_cache_path(identifier)
        cached.parent.mkdir(parents=True, exist_ok=True)
        try:
            if cached.is_file() and cached.stat().st_mtime_ns >= source.stat().st_mtime_ns:
                return cached
            temporary = cached.with_name(f".{cached.name}.{threading.get_ident()}.tmp")
            with Image.open(source) as image:
                image = ImageOps.exif_transpose(image)
                image.thumbnail((640, 800), Image.Resampling.LANCZOS)
                if image.mode != "RGB":
                    canvas = Image.new("RGB", image.size, "#0b0f14")
                    if "A" in image.getbands():
                        canvas.paste(image, mask=image.getchannel("A"))
                    else:
                        canvas.paste(image)
                    image = canvas
                image.save(temporary, format="JPEG", quality=84, optimize=True)
            os.replace(temporary, cached)
            return cached
        except (OSError, ValueError):
            try:
                temporary.unlink(missing_ok=True)
            except (OSError, UnboundLocalError):
                pass
            return source

    def _pdf_cover_path(self, source, identifier):
        converter = shutil.which("pdftoppm")
        if not converter:
            return None
        cached = self._cover_cache_path(identifier, pdf=True)
        temporary = None
        try:
            cached.parent.mkdir(parents=True, exist_ok=True)
            with self.server.pdf_cover_slots:
                if cached.is_file() and cached.stat().st_mtime_ns >= source.stat().st_mtime_ns:
                    return cached
                prefix = cached.with_name(f".{cached.stem}.{uuid.uuid4().hex}")
                temporary = Path(f"{prefix}.jpg")
                result = subprocess.run(
                    [converter, "-f", "1", "-l", "1", "-singlefile", "-scale-to", "640",
                     "-jpeg", "-jpegopt", "quality=84", str(source), str(prefix)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False,
                )
                if result.returncode != 0 or not temporary.is_file() or temporary.stat().st_size == 0:
                    return None
                os.replace(temporary, cached)
                return cached
        except (OSError, subprocess.TimeoutExpired):
            return None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def _trash_work(self, folder, identifier):
        root = self.server.config.download_root.resolve()
        folder = folder.resolve()
        if root not in folder.parents or HIDDEN_LIBRARY_DIRS.intersection(folder.relative_to(root).parts):
            raise ValueError("invalid work path")
        trash_root = self._trash_root(create=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target = trash_root / f"{folder.name}__deleted_{timestamp}_{uuid.uuid4().hex[:8]}"
        if target.parent != trash_root:
            raise ValueError("invalid trash path")
        os.replace(folder, target)
        try:
            self._cover_cache_path(identifier).unlink(missing_ok=True)
            self._cover_cache_path(identifier, pdf=True).unlink(missing_ok=True)
        except OSError:
            pass
        return target.name

    def _trash_root(self, create=False):
        root = self.server.config.download_root.resolve()
        trash_root = root / ".trash"
        if trash_root.is_symlink():
            raise ValueError("invalid trash root")
        if create:
            trash_root.mkdir(parents=True, exist_ok=True)
        if trash_root.resolve() != trash_root:
            raise ValueError("invalid trash root")
        return trash_root

    def _trash_path(self, identifier):
        try:
            name = self._decode_id(identifier)
            if Path(name).name != name or not TRASH_NAME_PATTERN.fullmatch(name):
                return None
            folder = self._trash_root() / name
            if folder.is_symlink() or not folder.is_dir():
                return None
            return folder
        except (ValueError, UnicodeDecodeError, binascii.Error, OSError):
            return None

    def _trash_record(self, folder):
        match = TRASH_NAME_PATTERN.fullmatch(folder.name)
        if not match or folder.is_symlink() or not folder.is_dir():
            return None
        original_name, deleted_stamp, _ = match.groups()
        if original_name in {".", ".."} or Path(original_name).name != original_name:
            return None
        metadata = {}
        metadata_path = folder / "meta.json"
        try:
            if metadata_path.is_file() and not metadata_path.is_symlink():
                try:
                    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                except (UnicodeError, ValueError, OSError):
                    metadata = {}
                if not isinstance(metadata, dict):
                    metadata = {}
            total_bytes = 0
            page_count = 0
            has_pdf = False
            for child in folder.iterdir():
                if child.is_symlink() or not child.is_file():
                    continue
                total_bytes += child.stat().st_size
                page_count += child.suffix.lower() in PAGE_SUFFIXES
                has_pdf = has_pdf or child.suffix.lower() == ".pdf"
            deleted_at = datetime.strptime(deleted_stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return {
                "id": self._pdf_id(folder.name),
                "title": str(metadata.get("title") or re.sub(r"\s+-\s+\d{4,}$", "", original_name) or original_name),
                "author": str(metadata.get("userName") or "未知作者"),
                "artwork_id": str(metadata.get("id") or ""),
                "original_name": original_name,
                "deleted_at": deleted_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
                "page_count": page_count,
                "has_pdf": has_pdf,
                "bytes": total_bytes,
            }
        except (OSError, ValueError, TypeError):
            return None

    def _list_trash(self):
        trash_root = self._trash_root()
        if not trash_root.is_dir():
            return []
        items = [record for folder in trash_root.iterdir() if (record := self._trash_record(folder))]
        return sorted(items, key=lambda item: item["deleted_at"], reverse=True)

    def _restore_trash(self, folder):
        record = self._trash_record(folder)
        if not record:
            raise ValueError("invalid trash entry")
        target = self.server.config.download_root.resolve() / record["original_name"]
        if target.exists() or target.is_symlink():
            raise FileExistsError("work already exists")
        # Linux renameat2 with RENAME_NOREPLACE prevents a concurrent download from replacing the target.
        if sys.platform.startswith("linux"):
            import ctypes

            libc = ctypes.CDLL(None, use_errno=True)
            libc.renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
            libc.renameat2.restype = ctypes.c_int
            result = libc.renameat2(-100, os.fsencode(folder), -100, os.fsencode(target), 1)
            if result != 0:
                error_number = ctypes.get_errno()
                raise OSError(error_number, os.strerror(error_number), str(target))
        else:
            os.rename(folder, target)
        return record

    def _purge_trash(self, folder):
        record = self._trash_record(folder)
        if not record:
            raise ValueError("invalid trash entry")
        shutil.rmtree(folder)
        return record

    def _send_binary(self, path, content_type=None, disposition=None, cache_seconds=3600):
        if not path or not path.is_file():
            self._json(404, {"error": "file_not_found"})
            return
        stat = path.stat()
        etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", f"private, max-age={cache_seconds}")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(stat.st_size))
        self.send_header("Cache-Control", f"private, max-age={cache_seconds}")
        self.send_header("ETag", etag)
        self.send_header("X-Content-Type-Options", "nosniff")
        if disposition:
            name = urllib.parse.quote(path.name)
            self.send_header("Content-Disposition", f"{disposition}; filename*=UTF-8''{name}")
        self.end_headers()
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _list_pdfs(self):
        items = []
        root = self.server.config.download_root
        for path in root.rglob("*.pdf"):
            try:
                resolved = path.resolve()
                if root.resolve() not in resolved.parents or not resolved.is_file():
                    continue
                stat = resolved.stat()
                relative = resolved.relative_to(root).as_posix()
                if HIDDEN_LIBRARY_DIRS.intersection(Path(relative).parts):
                    continue
                items.append(
                    {
                        "id": self._pdf_id(relative),
                        "name": resolved.name,
                        "collection": resolved.parent.name,
                        "relative_path": relative,
                        "bytes": stat.st_size,
                        "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc)
                        .isoformat(timespec="seconds")
                        .replace("+00:00", "Z"),
                    }
                )
            except OSError:
                continue
        return sorted(items, key=lambda item: item["modified_at"], reverse=True)

    def _send_pdf(self, path, download=False):
        if not path or not path.is_file():
            self._json(404, {"error": "pdf_not_found"})
            return
        name = urllib.parse.quote(path.name)
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(path.stat().st_size))
        disposition = "attachment" if download else "inline"
        self.send_header("Content-Disposition", f"{disposition}; filename*=UTF-8''{name}")
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    @staticmethod
    def _backup_file_signature(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    @staticmethod
    def _backup_entries(root):
        def walk_error(error):
            raise error

        entries = []
        for directory, children, files in os.walk(root, onerror=walk_error, followlinks=False):
            folder = Path(directory)
            children[:] = sorted(
                name for name in children
                if "\\" not in name
                and (not name.startswith(".") or (folder == root and name == ".trash"))
                and not (folder / name).is_symlink()
            )
            for name in sorted(files):
                if not is_library_file(name):
                    continue
                path = folder / name
                info = path.stat(follow_symlinks=False)
                if stat.S_ISREG(info.st_mode):
                    entries.append((path, info))
        return entries

    def _write_backup(self, archive, root, entries, tag_catalog):
        archive.writestr("library-tags.json", json.dumps(tag_catalog, ensure_ascii=False, indent=2) + "\n")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        for path, info in entries:
            signature = self._backup_file_signature(info)
            if path.resolve(strict=True) != path:
                raise OSError("backup source was replaced by a link")
            with os.fdopen(os.open(path, flags), "rb") as source:
                if self._backup_file_signature(os.fstat(source.fileno())) != signature:
                    raise OSError("backup source changed")
                modified = time.localtime(info.st_mtime)[:6]
                if not 1980 <= modified[0] <= 2107:
                    modified = (1980, 1, 1, 0, 0, 0)
                relative = path.relative_to(root).as_posix()
                member = zipfile.ZipInfo(f"downloads/{relative}", modified)
                member.file_size = info.st_size
                with archive.open(member, "w") as output:
                    shutil.copyfileobj(source, output, length=256 * 1024)
                if self._backup_file_signature(os.fstat(source.fileno())) != signature:
                    raise OSError("backup source changed")

    def _send_library_backup(self):
        if not self.server.library_backup_lock.acquire(blocking=False):
            self._json(409, {"error": "backup_busy", "message": "另一个备份正在下载，请稍后再试"})
            return
        try:
            try:
                with self.server.library_lock:
                    root = self.server.config.download_root.resolve(strict=True)
                    entries = self._backup_entries(root)
                    tags, assignments = self.server.tag_store.snapshot()
            except OSError:
                self._json(500, {"error": "backup_unavailable", "message": "无法读取备份文件，请稍后重试"})
                return

            catalog = {"version": 2, "tags": tags, "assignments": assignments}
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
            self.protocol_version = "HTTP/1.1"
            self.close_connection = True
            self.connection.settimeout(60)
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="pixd-backup-{stamp}.zip"')
                self.send_header("Cache-Control", "private, no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Connection", "close")
                self.end_headers()
                response = ChunkedDownload(self.wfile)
                with zipfile.ZipFile(response, "w", allowZip64=True) as archive:
                    self._write_backup(archive, root, entries, catalog)
                response.finish()
            except (OSError, RuntimeError):
                # An incomplete chunked response is reported as a failed download.
                self.log_error("library backup interrupted")
        finally:
            self.server.library_backup_lock.release()

    def _json(self, status, payload, extra_headers=None):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._headers(status)
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _cookie(self, name):
        raw = self.headers.get("Cookie", "")
        try:
            cookie = SimpleCookie()
            cookie.load(raw)
            morsel = cookie.get(name)
            return morsel.value if morsel else ""
        except Exception:
            return ""

    def _same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urllib.parse.urlparse(origin)
        return parsed.scheme in {"http", "https"} and parsed.netloc == self.headers.get("Host", "")

    def _pixiv_session_origin(self):
        if not self._private_client():
            return None
        try:
            hosts = self.headers.get_all("Host", [])
            if len(hosts) != 1:
                return None
            origin = f"http://{hosts[0]}"
            parsed = urllib.parse.urlsplit(origin)
            if not parsed.hostname or parsed.username is not None or parsed.path or parsed.query or parsed.fragment:
                return None
            port = parsed.port if parsed.port is not None else 80
            local_ip, local_port, *_ = self.connection.getsockname()
            peer = ipaddress.ip_address(self.client_address[0])
            if port == local_port:
                hostname = socket.gethostname().lower().rstrip(".").removesuffix(".local")
                if parsed.hostname in {hostname, f"{hostname}.local"}:
                    return origin
                if parsed.hostname == "localhost" and peer.is_loopback and ipaddress.ip_address(local_ip).is_loopback:
                    return origin
            address = ipaddress.ip_address(parsed.hostname)
            if port == local_port and address == ipaddress.ip_address(local_ip):
                return origin
            if peer.is_loopback and address in TAILSCALE_IPV4:
                return origin
        except ValueError:
            pass
        return None

    def _pixiv_login_access(self):
        origin = self._pixiv_session_origin()
        if not origin or self.headers.get_all("Origin", []) != [origin]:
            self._json(403, {"error": "origin_not_allowed", "message": "请从 RP4 的局域网或 Tailscale 面板入口打开 Pixiv 登录"})
            return None
        if not self._session_authorized():
            self._json(401, {"error": "unauthorized"})
            return None
        if self.headers.get_content_type() != "application/json":
            self._json(415, {"error": "json_required"})
            return None
        return hashlib.sha256(f"{origin}\0{self._cookie(SESSION_COOKIE)}".encode("utf-8")).hexdigest()

    def _browser_command(self, action, owner, payload):
        message = {"action": action, "owner": owner}
        for field in ("id", "kind", "revision", "frame_id", "x", "y", "amount", "key", "text"):
            if field in payload:
                message[field] = payload[field]
        if action == "start":
            message["proxy_url"] = self.server.config.proxy_url
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(13)
            client.connect(self.server.config.pixiv_login_socket)
            client.sendall(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")
            with client.makefile("rb") as stream:
                data = json.loads(stream.readline(1048576))
        if not isinstance(data, dict) or not isinstance(data.get("state"), str):
            raise ValueError("invalid login worker reply")
        return data

    def _save_browser_session(self, owner, payload, value):
        if not self.server.pixiv_session_change_lock.acquire(blocking=False):
            self._json(200, {"state": "opening"})
            return
        try:
            downloader = self.server.downloader
            try:
                cookie = normalize_pixiv_session(value)
                valid = downloader.verify_pixiv_session(cookie)
            except (OSError, HTTPException, ValueError, TypeError):
                valid = False
            if self._browser_command("finish", owner, {"id": payload["id"]})["state"] != "closed":
                self._json(409, {"error": "pixiv_login_expired", "message": "登录窗口已结束，请重新打开"})
                return
            if not valid:
                self._json(422, {"error": "pixiv_session_unverified", "message": "Pixiv 未确认此次登录，原会话已保留。请检查代理后重试。"})
                return
            with self.server.auth_lock:
                if not self._session_authorized():
                    self._json(401, {"error": "unauthorized"})
                    return
                try:
                    status = downloader.save_pixiv_session(cookie)
                except OSError:
                    self._json(500, {"error": "pixiv_session_save_failed", "message": "RP4 无法保存会话，原设置已保留"})
                    return
            self._json(200, {"state": "saved", "pixiv_auth": status})
        finally:
            self.server.pixiv_session_change_lock.release()

    def _handle_pixiv_login(self, action):
        owner = self._pixiv_login_access()
        if owner is None:
            return
        try:
            payload = self._read_json()
            if not isinstance(payload, dict):
                raise ValueError()
            if action != "start" and not re.fullmatch(r"[A-Za-z0-9_-]{32}", str(payload.get("id", ""))):
                raise ValueError()
            if action == "poll" and "frame_id" in payload:
                if type(payload["frame_id"]) is not int or not 0 <= payload["frame_id"] <= 100000:
                    raise ValueError()
            if action == "input" and (not isinstance(payload.get("text", ""), str) or len(payload.get("text", "")) > 512):
                raise ValueError()
        except (ValueError, TypeError):
            self._json(400, {"error": "invalid_request"})
            return
        try:
            result = self._browser_command(action, owner, payload)
            if result["state"] == "candidate" and action == "poll":
                self._save_browser_session(owner, payload, result.get("cookie"))
                return
            errors = {
                "busy": (409, "已有一个 Pixiv 登录窗口，请关闭后重试"),
                "expired": (409, "登录窗口已结束，请重新打开"),
                "proxy_required": (503, "登录需要 RP4 上的本地 HTTP 代理"),
                "browser_error": (502, "无法打开 Pixiv 登录页，请检查 RP4 浏览器组件或代理后重试"),
                "invalid": (400, "该操作不适用于当前登录窗口"),
            }
            if result["state"] in errors:
                status, message = errors[result["state"]]
                self._json(status, {"error": result["state"], "message": message})
                return
            fields = ("state", "id", "host", "revision", "frame_id", "image", "captcha_unavailable")
            self._json(200, {key: result[key] for key in fields if key in result})
        except (OSError, ValueError, TypeError):
            self._json(503, {"error": "pixiv_login_unavailable", "message": "RP4 登录浏览器暂时不可用"})

    def _clear_pixiv_session(self):
        if self._pixiv_login_access() is None:
            return
        if not self.server.pixiv_session_change_lock.acquire(blocking=False):
            self._json(409, {"error": "pixiv_session_busy", "message": "正在验证 Pixiv 会话，请稍后重试"})
            return
        try:
            try:
                status = self.server.downloader.save_pixiv_session("")
            except OSError:
                self._json(500, {"error": "pixiv_session_save_failed", "message": "RP4 无法保存会话设置"})
                return
            self._json(200, {"pixiv_auth": status, "can_manage": True})
        finally:
            self.server.pixiv_session_change_lock.release()

    def _refresh_pixiv_session(self):
        if self._pixiv_login_access() is None:
            return
        try:
            if self._read_json() != {}:
                raise ValueError("invalid refresh request")
        except (ValueError, TypeError):
            self._json(400, {"error": "invalid_request"})
            return
        if not self.server.pixiv_session_change_lock.acquire(blocking=False):
            self._json(409, {"error": "pixiv_session_busy", "message": "正在验证 Pixiv 会话，请稍后重试"})
            return
        try:
            try:
                status = self.server.downloader.refresh_pixiv_auth()
            except (OSError, HTTPException, ValueError, TypeError):
                self._json(502, {"error": "pixiv_check_unavailable", "message": "暂时无法向 Pixiv 验证，已保留上次结果"})
                return
            self._json(200, {"pixiv_auth": status})
        finally:
            self.server.pixiv_session_change_lock.release()

    def _session_authorized(self):
        token = self._cookie(SESSION_COOKIE)
        if not token:
            return False
        now = time.time()
        with self.server.auth_lock:
            expires = self.server.sessions.get(token)
            if not expires:
                return False
            if expires <= now:
                self.server.sessions.pop(token, None)
                return False
            return True

    def _login_allowed(self):
        now = time.time()
        address = self.client_address[0]
        with self.server.auth_lock:
            failures = self.server.login_failures.setdefault(address, deque())
            while failures and failures[0] <= now - LOGIN_WINDOW_SECONDS:
                failures.popleft()
            return len(failures) < LOGIN_MAX_FAILURES

    def _record_login_failure(self):
        with self.server.auth_lock:
            self.server.login_failures.setdefault(self.client_address[0], deque()).append(time.time())

    def _clear_login_failures(self):
        with self.server.auth_lock:
            self.server.login_failures.pop(self.client_address[0], None)

    def _create_session(self):
        token = secrets.token_urlsafe(32)
        with self.server.auth_lock:
            self.server.sessions[token] = time.time() + SESSION_SECONDS
        return token

    def _revoke_session(self):
        token = self._cookie(SESSION_COOKIE)
        if token:
            with self.server.auth_lock:
                self.server.sessions.pop(token, None)

    def _authorized(self):
        expected = self.server.config.api_token
        authorization = self.headers.get("Authorization", "")
        supplied = authorization[7:].strip() if authorization.lower().startswith("bearer ") else self.headers.get("X-API-Key", "")
        if bool(supplied) and hmac.compare_digest(supplied, expected):
            return True
        return self._session_authorized()

    def _guard(self, require_auth=True):
        if not self._private_client():
            self._json(403, {"error": "private_network_only"})
            return False
        if require_auth and not self._authorized():
            self._json(401, {"error": "unauthorized"})
            return False
        return True

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length < 1 or length > 16384:
            raise ValueError("invalid request body size")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _upload_pdf(self, parsed):
        name = urllib.parse.parse_qs(parsed.query).get("name", [""])[0]
        if not name or len(name) > 240 or not name.lower().endswith(".pdf"):
            self._json(400, {"error": "invalid_filename", "message": "请选择扩展名为 .pdf 的文件"})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/pdf":
            self._json(415, {"error": "invalid_content_type", "message": "只接受 PDF 文件"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._json(411, {"error": "content_length_required", "message": "上传请求需要文件长度"})
            return
        if length < 1:
            self._json(400, {"error": "empty_file", "message": "PDF 文件不能为空"})
            return
        if length > MAX_UPLOAD_BYTES:
            self._json(413, {"error": "file_too_large", "message": "PDF 最大 512 MB"})
            return

        root = self.server.config.download_root.resolve()
        title = safe_name(name[:-4], fallback="上传的 PDF", limit=80)
        incoming = root / ".incoming"
        temporary = None
        previous_timeout = self.connection.gettimeout()
        try:
            if shutil.disk_usage(root).free < length + MIN_FREE_AFTER_UPLOAD:
                self._json(507, {"error": "insufficient_storage", "message": "SD 卡剩余空间不足，已保留至少 1 GB 安全余量"})
                return
            if incoming.is_symlink():
                raise OSError("invalid upload staging directory")
            incoming.mkdir(mode=0o750, exist_ok=True)
            temporary = incoming / uuid.uuid4().hex
            temporary.mkdir(mode=0o750)
            pdf_path = temporary / f"{title}.pdf"
            self.connection.settimeout(60)
            remaining = length
            with pdf_path.open("xb") as handle:
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ConnectionError("upload interrupted")
                    handle.write(chunk)
                    remaining -= len(chunk)
                handle.flush()
                os.fsync(handle.fileno())
            with pdf_path.open("rb") as handle:
                if handle.read(5) != b"%PDF-":
                    self._json(400, {"error": "invalid_pdf", "message": "文件内容不是 PDF"})
                    return
            atomic_json(
                temporary / "meta.json",
                {"title": title, "userName": "本地上传", "origin": "upload", "originalFilename": name, "downloadedAt": utc_now()},
            )
            with self.server.library_lock:
                target = root / f"{title} - 本地PDF-{uuid.uuid4().hex[:12]}-u"
                if target.exists() or target.is_symlink():
                    raise FileExistsError("upload target exists")
                os.replace(temporary, target)
                work = self._work_record(target)
            if not work:
                raise OSError("uploaded work is unreadable")
            work["tag_ids"] = []
            work["folder_id"] = None
            self._json(201, {"ok": True, "work": work})
        except (ConnectionError, socket.timeout):
            self._json(400, {"error": "upload_interrupted", "message": "上传中断，请重试"})
        except OSError:
            self._json(500, {"error": "upload_failed", "message": "无法保存 PDF，请检查存储空间后重试"})
        finally:
            self.connection.settimeout(previous_timeout)
            if temporary is not None:
                shutil.rmtree(temporary, ignore_errors=True)

    def do_OPTIONS(self):
        if not self._private_client():
            self._json(403, {"error": "private_network_only"})
            return
        self._headers(204)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/":
            self._static(self.server.config.web_root / "index.html", "text/html; charset=utf-8")
            return
        if path == "/app.js":
            self._static(self.server.config.web_root / "app.js", "text/javascript; charset=utf-8")
            return
        if path == "/style.css":
            self._static(self.server.config.web_root / "style.css", "text/css; charset=utf-8")
            return
        if path in {"/vendor/pdf.mjs", "/vendor/pdf.worker.mjs"}:
            self._static(self.server.config.web_root / path.lstrip("/"), "text/javascript; charset=utf-8")
            return
        if path == "/favicon.ico":
            self._static(self.server.config.web_root / "favicon.ico", "image/vnd.microsoft.icon")
            return
        if path == "/api/v1/appearance":
            if not self._guard(require_auth=False):
                return
            with self.server.appearance_lock:
                custom = self._background_path().is_file()
            self._json(200, {"custom_background": custom})
            return
        if path == "/api/v1/appearance/background":
            if not self._guard(require_auth=False):
                return
            self._send_background()
            return
        if path == "/healthz":
            if not self._guard(require_auth=False):
                return
            active = next((job for job in self.server.store.list(10) if job.get("state") in ACTIVE_STATES), None)
            self._json(200, {"ok": True, "version": VERSION, "queue_depth": self.server.downloader.queue.qsize(), "active": bool(active)})
            return
        if path == "/api/v1/session":
            if not self._guard(require_auth=False):
                return
            authenticated = self._authorized()
            self._json(200, {"authenticated": authenticated})
            return
        if not self._guard():
            return
        if path == "/api/v1/library-backup":
            self._send_library_backup()
            return
        if path == "/api/v1/pixiv-session":
            if not self._session_authorized():
                self._json(401, {"error": "unauthorized"})
                return
            self._json(200, {
                "pixiv_auth": dict(self.server.downloader.auth_status),
                "can_manage": bool(self._pixiv_session_origin()),
                "browser_available": Path(self.server.config.pixiv_login_socket).exists(),
            })
            return
        if path == "/api/v1/status":
            jobs = self.server.store.list(100)
            counts = {}
            for job in jobs:
                counts[job["state"]] = counts.get(job["state"], 0) + 1
            active = next((job for job in jobs if job.get("state") in ACTIVE_STATES), None)
            self._json(
                200,
                {
                    "version": VERSION,
                    "hostname": socket.gethostname(),
                    "queue_depth": self.server.downloader.queue.qsize(),
                    "counts": counts,
                    "active_job": active,
                    "proxy": self.server.downloader._proxy_state(),
                    "pixiv_auth": dict(self.server.downloader.auth_status),
                    "download_root": str(self.server.config.download_root),
                },
            )
            return
        if path == "/api/v1/jobs":
            query = urllib.parse.parse_qs(parsed.query)
            requested = query.get("limit", ["50"])[0]
            try:
                limit = None if requested == "all" else max(1, min(100, int(requested)))
            except ValueError:
                self._json(400, {"error": "invalid_limit", "message": "limit 应为数字或 all"})
                return
            self._json(200, {"jobs": self.server.store.list(limit)})
            return
        if path == "/api/v1/works":
            tags, assignments = self.server.tag_store.snapshot()
            works = self._list_works(include_storage=True)
            for work in works:
                ids = assignments.get(work["id"], [])
                work["tag_ids"] = ids
                work["folder_id"] = ids[0] if ids else None
            self._json(200, {"works": works, "library_tags": tags, "folders": tags})
            return
        if path in ("/api/v1/library-tags", "/api/v1/folders"):
            tags, _ = self.server.tag_store.snapshot()
            self._json(200, {"folders" if path.endswith("/folders") else "library_tags": tags})
            return
        if path == "/api/v1/trash":
            try:
                self._json(200, {"items": self._list_trash()})
            except (OSError, ValueError):
                self._json(500, {"error": "trash_unavailable", "message": "无法读取回收站"})
            return
        work_match = re.fullmatch(
            r"/api/v1/works/([A-Za-z0-9_-]+)(?:/(cover|pdf|pdf-page-count|pages/(\d+)))?",
            path,
        )
        if work_match:
            identifier, action, page_value = work_match.groups()
            folder = self._work_path(identifier)
            if action == "pdf-page-count":
                pdf = self._work_pdf(folder) if folder else None
                if not pdf:
                    self._json(404, {"error": "file_not_found"})
                    return
                try:
                    stat = pdf.stat()
                    with self.server.pdf_page_count_slots:
                        count = pdf_page_count(pdf, (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino))
                except (OSError, subprocess.TimeoutExpired):
                    count = None
                self._json(200, {"page_count": count})
                return
            work = self._work_record(folder, include_pages=not action) if folder else None
            if not work:
                self._json(404, {"error": "work_not_found"})
                return
            if not action:
                ids = self.server.tag_store.ids_for(identifier)
                work["tag_ids"] = ids
                work["folder_id"] = ids[0] if ids else None
                self._json(200, work)
                return
            if action == "cover":
                self._send_binary(self._cover_path(folder, identifier), cache_seconds=86400)
                return
            if action == "pdf":
                query = urllib.parse.parse_qs(parsed.query)
                self._send_pdf(self._work_pdf(folder), download=query.get("download", ["0"])[0] == "1")
                return
            pages = self._work_pages(folder)
            index = int(page_value)
            if index < 0 or index >= len(pages):
                self._json(404, {"error": "page_not_found"})
                return
            self._send_binary(pages[index], cache_seconds=86400)
            return
        if path == "/api/v1/pdfs":
            self._json(200, {"pdfs": self._list_pdfs()})
            return
        pdf_match = re.fullmatch(r"/api/v1/pdfs/([A-Za-z0-9_-]+)", path)
        if pdf_match:
            query = urllib.parse.parse_qs(parsed.query)
            self._send_pdf(self._pdf_path(pdf_match.group(1)), download=query.get("download", ["0"])[0] == "1")
            return
        match = re.fullmatch(r"/api/v1/jobs/([0-9a-f]{32})", path)
        if match:
            job = self.server.store.get(match.group(1))
            self._json(200 if job else 404, job or {"error": "job_not_found"})
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/api/v1/session":
            if not self._guard(require_auth=False):
                return
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            if not self._login_allowed():
                self._json(429, {"error": "too_many_login_attempts", "message": "请在 10 分钟后重试"})
                return
            try:
                payload = self._read_json()
                passcode = payload.get("passcode")
                if passcode is None:
                    valid_credentials = verify_console_credentials(
                        self.server.config,
                        payload.get("username", ""),
                        payload.get("password", ""),
                    )
                else:
                    valid_credentials = verify_console_passcode(self.server.config, passcode)
            except (ValueError, TypeError, json.JSONDecodeError):
                self._json(400, {"error": "invalid_request"})
                return
            if not valid_credentials:
                self._record_login_failure()
                self._json(401, {"error": "invalid_credentials", "message": "账号、密码或口令错误"})
                return
            self._clear_login_failures()
            token = self._create_session()
            cookie = (
                f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; "
                f"Max-Age={SESSION_SECONDS}"
            )
            self._json(200, {"authenticated": True}, {"Set-Cookie": cookie})
            return
        if path == "/api/v1/logout":
            if not self._guard(require_auth=False):
                return
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            self._revoke_session()
            self._json(
                200,
                {"authenticated": False},
                {"Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"},
            )
            return
        if not self._guard():
            return
        if path == "/api/v1/pixiv-session/clear":
            self._clear_pixiv_session()
            return
        if path == "/api/v1/pixiv-session/refresh":
            self._refresh_pixiv_session()
            return
        if path in {f"/api/v1/pixiv-login/{action}" for action in ("start", "poll", "input", "cancel")}:
            self._handle_pixiv_login(path.rsplit("/", 1)[1])
            return
        if path == "/api/v1/appearance/background":
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            self._upload_background()
            return
        if path == "/api/v1/appearance/background/reset":
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            try:
                with self.server.appearance_lock:
                    self._background_path().unlink(missing_ok=True)
            except OSError:
                self._json(500, {"error": "background_reset_failed", "message": "恢复默认背景失败"})
                return
            self._json(200, {"ok": True, "custom_background": False})
            return
        if path == "/api/v1/uploads":
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            self._upload_pdf(parsed)
            return
        catalog_match = re.fullmatch(r"/api/v1/(library-tags|folders)(?:/([0-9a-f]{32})/(rename|delete))?", path)
        work_tags_match = re.fullmatch(r"/api/v1/works/([A-Za-z0-9_-]+)/(tags|folder)", path)
        reorder_tags = path == "/api/v1/library-tags/reorder"
        if reorder_tags or catalog_match or work_tags_match:
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            legacy = path.endswith("/folder") or bool(catalog_match and catalog_match.group(1) == "folders")
            key = "folder" if legacy else "tag"
            store = self.server.tag_store
            try:
                payload = self._read_json()
                if not isinstance(payload, dict):
                    raise ValueError("请求内容无效")
                with self.server.library_lock:
                    if reorder_tags:
                        tags = store.reorder(payload.get("tag_ids"))
                        if tags is None:
                            self._json(409, {"error": "tag_catalog_changed", "message": "标签列表已更新，请重新排序"})
                        else:
                            self._json(200, {"library_tags": tags})
                    elif catalog_match:
                        _, tag_id, action = catalog_match.groups()
                        if action is None:
                            tag = store.create(payload.get("name"))
                            self._json(201, {key: tag})
                        elif action == "rename":
                            tag = store.rename(tag_id, payload.get("name"))
                            self._json(200, {key: tag})
                        else:
                            store.delete(tag_id)
                            self._json(200, {"ok": True})
                    else:
                        work_id = work_tags_match.group(1)
                        work_path = self._work_path(work_id)
                        if not work_path or not self._work_record(work_path):
                            self._json(404, {"error": "work_not_found", "message": "作品不存在"})
                            return
                        if legacy:
                            ids = store.assign_folder(work_id, payload.get("folder_id"))
                            self._json(200, {"ok": True, "work_id": work_id, "folder_id": ids[0] if ids else None})
                        else:
                            if ("add_tag_id" in payload) == ("tag_ids" in payload):
                                raise ValueError("请提供 tag_ids 或 add_tag_id")
                            ids = store.add(work_id, payload["add_tag_id"]) if "add_tag_id" in payload else store.assign(work_id, payload["tag_ids"])
                            self._json(200, {"ok": True, "work_id": work_id, "tag_ids": ids})
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self._json(400, {"error": "invalid_request", "message": str(error)})
            except FileExistsError as error:
                self._json(409, {"error": f"{key}_exists", "message": str(error)})
            except KeyError:
                self._json(404, {"error": f"{key}_not_found", "message": "标签不存在"})
            except OSError:
                self._json(500, {"error": f"{key}_store_unavailable", "message": "无法保存标签设置"})
            return
        trash_match = re.fullmatch(r"/api/v1/trash/([A-Za-z0-9_-]+)/(restore|purge)", path)
        if trash_match:
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            identifier, action = trash_match.groups()
            with self.server.library_lock:
                folder = self._trash_path(identifier)
                record = self._trash_record(folder) if folder else None
                if not record:
                    self._json(404, {"error": "trash_not_found", "message": "回收站条目不存在"})
                    return
                if action == "purge":
                    try:
                        payload = self._read_json()
                    except (ValueError, TypeError, json.JSONDecodeError):
                        self._json(400, {"error": "invalid_request"})
                        return
                    if not isinstance(payload, dict) or payload.get("confirm") != "永久删除":
                        self._json(400, {"error": "confirmation_required", "message": "请输入“永久删除”确认"})
                        return
                try:
                    if action == "restore":
                        if any(
                            str(job.get("artwork_id") or "") == record["artwork_id"]
                            and job.get("state") in (ACTIVE_STATES | {"QUEUED"})
                            for job in self.server.store.list(self.server.store.max_jobs)
                        ):
                            self._json(409, {"error": "work_busy", "message": "同一作品正在排队或下载，请稍后恢复"})
                            return
                        result = self._restore_trash(folder)
                    else:
                        result = self._purge_trash(folder)
                except FileExistsError:
                    self._json(409, {"error": "restore_conflict", "message": "书架已有同名作品目录，请先处理冲突"})
                    return
                except (OSError, ValueError):
                    self._json(500, {"error": "trash_action_failed", "message": "回收站操作失败"})
                    return
            self._json(200, {"ok": True, "action": action, "item": result})
            return
        delete_match = re.fullmatch(r"/api/v1/works/([A-Za-z0-9_-]+)/delete", path)
        if delete_match:
            if not self._same_origin():
                self._json(403, {"error": "origin_not_allowed"})
                return
            with self.server.library_lock:
                identifier = delete_match.group(1)
                folder = self._work_path(identifier)
                work = self._work_record(folder) if folder else None
                if not work:
                    self._json(404, {"error": "work_not_found", "message": "作品不存在或已被删除"})
                    return
                busy = next(
                    (
                        job
                        for job in self.server.store.list(self.server.store.max_jobs)
                        if str(job.get("artwork_id") or "") == work["artwork_id"]
                        and job.get("state") in (ACTIVE_STATES | {"QUEUED"})
                    ),
                    None,
                )
                if busy:
                    self._json(409, {"error": "work_busy", "message": "作品仍在排队或处理中，不能删除"})
                    return
                try:
                    trash_name = self._trash_work(folder, identifier)
                except (OSError, ValueError):
                    self._json(500, {"error": "delete_failed", "message": "无法将作品移到回收站"})
                    return
            self._json(
                200,
                {
                    "ok": True,
                    "deleted": {
                        "id": work["id"],
                        "artwork_id": work["artwork_id"],
                        "title": work["title"],
                    },
                    "recoverable": True,
                    "trash_name": trash_name,
                },
            )
            return
        if path == "/api/v1/jobs":
            try:
                payload = self._read_json()
                if not isinstance(payload, dict) or not isinstance(payload.get("force", False), bool):
                    raise ValueError("请求内容无效")
                value = payload.get("input") or payload.get("url") or payload.get("id")
                artwork_id = parse_artwork_id(value)
                with self.server.enqueue_lock:
                    conflict = self._download_conflict(artwork_id)
                    if conflict and not payload.get("force", False):
                        self._json(409, {
                            "error": "duplicate_artwork",
                            "message": "该作品已在下载任务中或书架中，请确认是否继续",
                            "duplicate": conflict,
                        })
                        return
                    job = self.server.downloader.enqueue(value)
                self._json(202, {"ok": True, "job": job})
            except (ValueError, TypeError) as error:
                self._json(400, {"error": "invalid_input", "message": str(error)})
            return
        match = re.fullmatch(r"/api/v1/jobs/([0-9a-f]{32})/cancel", path)
        if match:
            job = self.server.store.request_cancel(match.group(1))
            self._json(200 if job else 404, {"ok": bool(job), "job": job} if job else {"error": "job_not_found"})
            return
        self._json(404, {"error": "not_found"})


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, config, store, downloader):
        super().__init__(address, handler)
        self.config = config
        self.store = store
        self.downloader = downloader
        self.auth_lock = threading.RLock()
        self.sessions = {}
        self.login_failures = {}
        self.library_lock = threading.RLock()
        self.library_backup_lock = threading.Lock()
        self.enqueue_lock = threading.RLock()
        self.pdf_cover_slots = threading.BoundedSemaphore(2)
        self.pdf_page_count_slots = threading.BoundedSemaphore(2)
        self.pixiv_session_change_lock = threading.Lock()
        self.appearance_lock = threading.RLock()
        self.tag_store = TagStore(config.state_root / "library-tags.json", config.state_root / "library-folders.json")
        self.folder_store = self.tag_store


def check_config(config):
    result = {
        "version": VERSION,
        "cookie_present": bool(config.cookie),
        "api_token_present": len(config.api_token) >= 32,
        "console_auth_configured": bool(config.console_auth),
        "download_root": str(config.download_root),
        "proxy_url": config.proxy_url,
        "max_attempts": config.max_attempts,
    }
    print(json.dumps(result, ensure_ascii=False))


def validate_cookie(config, artwork_id):
    cookie = sys.stdin.read().strip()
    if not cookie or "PHPSESSID=" not in cookie:
        print(json.dumps({"valid": False, "error": "PHPSESSID_missing"}, separators=(",", ":")))
        raise SystemExit(1)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": config.proxy_url, "https": config.proxy_url})
    )
    request = urllib.request.Request(
        f"https://www.pixiv.net/ajax/illust/{parse_artwork_id(artwork_id)}?time={int(time.time() * 1000)}",
        headers={
            "Referer": "https://www.pixiv.net/",
            "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 PixivDownloader/2.0",
            "Accept": "application/json,text/html,*/*",
        },
    )
    request.add_unredirected_header("Cookie", cookie)
    try:
        with opener.open(request, timeout=config.request_timeout) as response:
            data = json.load(response)
        body = data.get("body") or {}
        original = (body.get("urls") or {}).get("original")
        valid = response.status == 200 and not data.get("error") and bool(original)
        print(
            json.dumps(
                {"valid": valid, "http": response.status, "original_available": bool(original)},
                separators=(",", ":"),
            )
        )
        if not valid:
            raise SystemExit(1)
    except urllib.error.HTTPError as error:
        print(json.dumps({"valid": False, "http": error.code, "error": "authentication_failed"}, separators=(",", ":")))
        raise SystemExit(1)


def set_console_credentials(config, username):
    username = str(username)
    password = sys.stdin.read()
    if not username or len(username) > 128:
        raise RuntimeError("console username is invalid")
    if len(password) < 10 or len(password) > 512:
        raise RuntimeError("console password must be between 10 and 512 characters")
    iterations = 310000
    salt = secrets.token_bytes(24)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    record = {
        "version": 1,
        "username": username,
        "algorithm": "pbkdf2_hmac_sha256",
        "iterations": iterations,
        "salt_hex": salt.hex(),
        "password_hash_hex": digest.hex(),
        "updated_at": utc_now(),
    }
    atomic_json(config.console_auth_file, record, mode=0o640)
    print(json.dumps({"configured": True, "algorithm": record["algorithm"], "iterations": iterations}))


def set_console_passcode(config):
    passcode = sys.stdin.read()
    if re.fullmatch(r"[a-z]{4}", passcode) is None:
        raise RuntimeError("console passcode must be exactly four lowercase letters")
    record = dict(config.console_auth)
    if not record.get("username") or not record.get("password_hash_hex"):
        raise RuntimeError("console account credentials must be configured first")
    salt = secrets.token_bytes(24)
    digest = hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), salt, PASSCODE_ITERATIONS)
    record.update({
        "passcode_algorithm": "pbkdf2_hmac_sha256",
        "passcode_iterations": PASSCODE_ITERATIONS,
        "passcode_salt_hex": salt.hex(),
        "passcode_hash_hex": digest.hex(),
    })
    atomic_json(config.console_auth_file, record, mode=0o640)
    print(json.dumps({"configured": True, "algorithm": record["passcode_algorithm"], "iterations": PASSCODE_ITERATIONS}))


def main():
    parser = argparse.ArgumentParser(description="Pixiv artwork downloader service")
    parser.add_argument("--config", default=os.getenv("PIXIVDL_CONFIG", "/etc/pixiv-downloader/config.json"))
    parser.add_argument("--check-config", action="store_true")
    parser.add_argument("--validate-cookie-stdin", metavar="ARTWORK_ID")
    parser.add_argument("--set-console-credentials-stdin", metavar="USERNAME")
    parser.add_argument("--set-console-passcode-stdin", action="store_true")
    args = parser.parse_args()
    config = Config(args.config)
    if args.check_config:
        check_config(config)
        return
    if args.validate_cookie_stdin:
        validate_cookie(config, args.validate_cookie_stdin)
        return
    if args.set_console_credentials_stdin:
        set_console_credentials(config, args.set_console_credentials_stdin)
        return
    if args.set_console_passcode_stdin:
        set_console_passcode(config)
        return
    store = JobStore(config.state_root, config.max_jobs)
    downloader = Downloader(config, store)
    server = ApiServer((config.bind_host, config.bind_port), ApiHandler, config, store, downloader)
    print(f"Pixiv Downloader {VERSION} listening on {config.bind_host}:{config.bind_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
