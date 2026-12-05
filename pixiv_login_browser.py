"""Socket-activated, temporary Chromium sessions for interactive Pixiv login."""

import asyncio
import base64
import json
import os
import re
import secrets
import socket
import time
from contextlib import suppress
from urllib.parse import urlsplit

LOGIN_URL = "https://accounts.pixiv.net/login"
PIXIV_HOME = "https://www.pixiv.net/"
PAGE_HOSTS = {"accounts.pixiv.net", "www.pixiv.net", "pixiv.net"}
CAPTCHA_HOSTS = {"www.google.com", "www.gstatic.com", "www.recaptcha.net", "recaptcha.net", "recaptcha.google.com"}
WIDTH, HEIGHT = 480, 620
FRAME_WAIT_SECONDS = 0.8
KEYS = {"Backspace", "Delete", "Tab", "Shift+Tab", "Enter", "Escape", "ArrowLeft", "ArrowRight",
        "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown", "ControlOrMeta+a"}


def allowed_tunnel(host):
    return host in PAGE_HOSTS or host.endswith((".pixiv.net", ".pximg.net")) or host in CAPTCHA_HOSTS


def captcha_resource(request):
    target = urlsplit(request.url)
    if target.hostname not in CAPTCHA_HOSTS or not target.path.startswith("/recaptcha/"):
        return None
    if request.resource_type in {"script", "document", "image", "xhr", "fetch"}:
        return target.path.rsplit("/", 1)[-1]
    return None


async def relay_bytes(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


class PixivProxy:
    def __init__(self, upstream):
        self.host = upstream.hostname
        self.port = upstream.port
        self.connections = set()
        self.server = None

    async def start(self):
        self.server = await asyncio.start_server(self.tunnel, "127.0.0.1", 0, limit=8192)
        return f"http://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"

    async def close(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        tasks = tuple(self.connections)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def tunnel(self, client_reader, client_writer):
        task = asyncio.current_task()
        self.connections.add(task)
        upstream_writer = None
        pumps = []
        try:
            request = await asyncio.wait_for(client_reader.readuntil(b"\r\n\r\n"), 5)
            target = re.fullmatch(rb"CONNECT ([a-zA-Z0-9.-]+):443 HTTP/1\.[01]", request.split(b"\r\n", 1)[0])
            if not target or not allowed_tunnel(target[1].decode("ascii").lower()):
                client_writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                await client_writer.drain()
                return
            upstream_reader, upstream_writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port, limit=8192), 5)
            upstream_writer.write(b"CONNECT " + target[1] + b":443 HTTP/1.1\r\nHost: " + target[1] + b":443\r\n\r\n")
            await upstream_writer.drain()
            response = await asyncio.wait_for(upstream_reader.readuntil(b"\r\n\r\n"), 12)
            if not re.match(rb"HTTP/1\.[01] 200(?: |\r\n)", response):
                client_writer.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n")
                await client_writer.drain()
                return
            client_writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            await client_writer.drain()
            pumps = [asyncio.create_task(relay_bytes(client_reader, upstream_writer)),
                     asyncio.create_task(relay_bytes(upstream_reader, client_writer))]
            await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
        except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
            pass
        finally:
            for pump in pumps:
                pump.cancel()
            client_writer.close()
            if upstream_writer:
                upstream_writer.close()
            await asyncio.gather(*pumps, return_exceptions=True)
            self.connections.discard(task)


class BrowserAttempt:
    def __init__(self, owner, upstream):
        self.owner = owner
        self.id = secrets.token_urlsafe(24)
        self.started = self.seen = time.monotonic()
        self.proxy = PixivProxy(upstream)
        self.playwright = self.browser = self.page = self.cast = None
        self.revision = 0
        self.frame_id = 0
        self.frame = None
        self.frame_changed = asyncio.Event()
        self.input_gate = asyncio.Lock()
        self.captcha_failures = set()
        self.startup = asyncio.create_task(self.open())

    async def open(self):
        from playwright.async_api import async_playwright

        proxy = await self.proxy.start()
        self.playwright = await async_playwright().start()
        executable = os.getenv("PIXIV_LOGIN_CHROMIUM")
        browser_options = {"executable_path": executable} if executable else {"channel": "chromium"}
        self.browser = await self.playwright.chromium.launch(
            **browser_options, chromium_sandbox=True, timeout=15000,
            proxy={"server": proxy, "bypass": "<-loopback>"},
            args=["--disable-quic"],
        )
        context = await self.browser.new_context(
            viewport={"width": WIDTH, "height": HEIGHT},
            accept_downloads=False, service_workers="block", locale="zh-CN",
        )
        self.page = await context.new_page()
        context.on("page", lambda popup: asyncio.create_task(popup.close()))
        self.page.on("framenavigated", self.navigated)
        self.page.on("requestfailed", self.request_failed)
        self.page.on("response", self.received_response)
        self.cast = await context.new_cdp_session(self.page)
        self.cast.on("Page.screencastFrame", self.receive_frame)
        await self.cast.send("Page.startScreencast", {
            "format": "jpeg", "quality": 72, "maxWidth": WIDTH, "maxHeight": HEIGHT,
            "maxFramesInFlight": 1, "sendLastFrame": True,
        })
        await self.page.goto(LOGIN_URL, wait_until="commit", timeout=25000)

    def navigated(self, frame):
        if frame == self.page.main_frame:
            self.revision += 1
            self.frame = None
            self.captcha_failures.clear()
            self.frame_changed.set()

    def request_failed(self, request):
        resource = captcha_resource(request)
        if resource and request.failure != "net::ERR_ABORTED":
            self.captcha_failures.add(resource)

    def received_response(self, response):
        resource = captcha_resource(response.request)
        if resource:
            if response.status >= 400:
                self.captcha_failures.add(resource)
            elif response.ok:
                self.captcha_failures.discard(resource)

    def set_frame(self, image):
        self.frame_id += 1
        self.frame = image
        self.frame_changed.set()

    async def receive_frame(self, frame):
        if self.hostname():
            self.set_frame(frame["data"])
        # Backpressure limits Chromium's encoding rate without blocking user input.
        await asyncio.sleep(0.07)
        with suppress(Exception):
            await self.cast.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})

    def hostname(self):
        target = urlsplit(self.page.url)
        return target.hostname if target.scheme == "https" and target.netloc in PAGE_HOSTS else None

    def expired(self):
        now = time.monotonic()
        return now - self.started >= 300 or now - self.seen >= 35

    async def poll(self, seen_frame):
        host = self.hostname()
        if not host:
            return {"state": "browser_error" if self.page.url.startswith("chrome-error:") else "unsupported"}
        revision = self.revision
        if self.frame is None or self.frame_id == seen_frame:
            self.frame_changed.clear()
            with suppress(TimeoutError):
                await asyncio.wait_for(self.frame_changed.wait(), FRAME_WAIT_SECONDS)
        if revision != self.revision or host != self.hostname():
            return {"state": "opening"}
        if self.frame is None:
            # A frame can be missed when Chromium has just committed a navigation.
            capture = await self.page.screenshot(type="jpeg", quality=72, timeout=2500)
            if revision != self.revision or host != self.hostname():
                return {"state": "opening"}
            if self.frame is None:
                self.set_frame(base64.b64encode(capture).decode("ascii"))

        candidates = set()
        for cookie in await self.page.context.cookies(PIXIV_HOME):
            if cookie["name"] == "PHPSESSID":
                account, _, token = cookie["value"].partition("_")
                if account.isascii() and account.isdecimal() and token:
                    candidates.add(cookie["value"])
        if len(candidates) == 1:
            return {"state": "candidate", "cookie": candidates.pop()}
        if revision != self.revision or host != self.hostname():
            return {"state": "opening"}
        result = {
            "state": "ready", "host": host, "revision": revision, "frame_id": self.frame_id,
            "captcha_unavailable": bool(self.captcha_failures),
        }
        if self.frame_id != seen_frame:
            result["image"] = self.frame
        return result

    async def input(self, data):
        if data.get("revision") != self.revision or not self.hostname():
            return {"state": "updated"}
        event = data.get("kind")
        if event == "text":
            value = data.get("text")
            if not isinstance(value, str) or not 1 <= len(value) <= 512 or not value.isprintable():
                return {"state": "invalid"}
            await self.page.keyboard.insert_text(value)
        elif event == "key" and isinstance(data.get("key"), str) and data["key"] in KEYS:
            await self.page.keyboard.press(data["key"])
        elif event in {"click", "scroll"}:
            x, y = data.get("x"), data.get("y")
            if type(x) is not int or type(y) is not int or not (0 <= x < WIDTH and 0 <= y < HEIGHT):
                return {"state": "invalid"}
            if event == "click":
                await self.page.mouse.click(x, y)
            else:
                amount = data.get("amount")
                if type(amount) is not int or abs(amount) > 1000:
                    return {"state": "invalid"}
                await self.page.mouse.move(x, y)
                await self.page.mouse.wheel(0, amount)
        else:
            return {"state": "invalid"}
        return {"state": "updated"}

    async def close(self):
        self.startup.cancel()
        await asyncio.gather(self.startup, return_exceptions=True)
        try:
            if self.playwright:
                with suppress(Exception):
                    await asyncio.wait_for(self.playwright.stop(), 4)
        finally:
            await self.proxy.close()


class LoginWorker:
    def __init__(self):
        self.attempt = None
        self.closing = False

    async def close(self, attempt):
        if self.attempt is attempt:
            self.attempt = None
            self.closing = True
            try:
                await attempt.close()
            finally:
                self.closing = False

    async def reap(self):
        while True:
            await asyncio.sleep(2)
            if self.attempt and self.attempt.expired():
                await self.close(self.attempt)

    async def handle(self, data):
        action, owner = data.get("action"), data.get("owner")
        attempt = self.attempt
        if action == "start":
            if attempt or self.closing:
                return {"state": "busy"}
            upstream = urlsplit(data.get("proxy_url", ""))
            if upstream.scheme != "http" or not upstream.port or upstream.netloc != f"127.0.0.1:{upstream.port}" or upstream.path not in ("", "/") or upstream.query or upstream.fragment:
                return {"state": "proxy_required"}
            self.attempt = BrowserAttempt(owner, upstream)
            return {"state": "opening", "id": self.attempt.id}
        if not attempt or owner != attempt.owner or data.get("id") != attempt.id:
            return {"state": "expired"}
        if attempt.expired():
            await self.close(attempt)
            return {"state": "expired"}
        if action in {"cancel", "finish"}:
            await self.close(attempt)
            return {"state": "closed"}
        attempt.seen = time.monotonic()
        if not attempt.startup.done():
            return {"state": "opening"}
        try:
            attempt.startup.result()
            if action == "poll":
                return await attempt.poll(data.get("frame_id"))
            async with attempt.input_gate:
                return await attempt.input(data)
        except Exception:
            if self.attempt is not attempt:
                return {"state": "expired"}
            await self.close(attempt)
            return {"state": "browser_error"}

    async def accept(self, reader, writer):
        try:
            request = json.loads(await asyncio.wait_for(reader.readline(), 3))
            result = await asyncio.wait_for(self.handle(request), 9)
        except Exception:
            result = {"state": "browser_error"}
        try:
            writer.write(json.dumps(result).encode("ascii") + b"\n")
            await writer.drain()
        except OSError:
            pass
        finally:
            writer.close()


async def main():
    if os.getenv("LISTEN_PID") != str(os.getpid()) or os.getenv("LISTEN_FDS") != "1":
        raise SystemExit("Start the browser worker through its systemd socket.")
    worker = LoginWorker()
    server = await asyncio.start_unix_server(worker.accept, sock=socket.socket(fileno=3), limit=8192)
    async with server:
        await asyncio.gather(server.serve_forever(), worker.reap())


if __name__ == "__main__":
    asyncio.run(main())
