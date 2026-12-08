#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root" >&2
  exit 1
fi

if ! python3 -c 'import img2pdf' >/dev/null 2>&1 || ! command -v pdfinfo >/dev/null 2>&1 || ! command -v pdftoppm >/dev/null 2>&1; then
  echo "Missing PDF dependencies. Install: apt-get install -y python3-img2pdf poppler-utils" >&2
  exit 1
fi

SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if ! id pixivdl >/dev/null 2>&1; then
  useradd --system --home /nonexistent --shell /usr/sbin/nologin pixivdl
fi

install -d -o root -g root -m 0755 /opt/pixiv-downloader
install -d -o root -g root -m 0755 /opt/pixiv-downloader/web
install -d -o root -g root -m 0755 /opt/pixiv-downloader/web/vendor
install -d -o root -g pixivdl -m 0750 /etc/pixiv-downloader
install -d -o pixivdl -g pixivdl -m 0750 /srv/pixiv-downloader/downloads
install -d -o pixivdl -g pixivdl -m 0750 /var/lib/pixiv-downloader
install -d -o pixivdl -g pixivdl -m 0750 /var/lib/pixiv-downloader/jobs
install -d -o pixivdl -g pixivdl -m 0750 /var/lib/pixiv-downloader/covers
install -o root -g root -m 0755 "$SOURCE_DIR/pixiv_downloader.py" /opt/pixiv-downloader/pixiv_downloader.py
install -o root -g root -m 0644 "$SOURCE_DIR/pixiv_login_browser.py" /opt/pixiv-downloader/pixiv_login_browser.py
install -o root -g root -m 0644 "$SOURCE_DIR/web/index.html" /opt/pixiv-downloader/web/index.html
install -o root -g root -m 0644 "$SOURCE_DIR/web/favicon.ico" /opt/pixiv-downloader/web/favicon.ico
install -o root -g root -m 0644 "$SOURCE_DIR/web/app.js" /opt/pixiv-downloader/web/app.js
install -o root -g root -m 0644 "$SOURCE_DIR/web/style.css" /opt/pixiv-downloader/web/style.css
install -o root -g root -m 0644 "$SOURCE_DIR/web/vendor/pdf.mjs" /opt/pixiv-downloader/web/vendor/pdf.mjs
install -o root -g root -m 0644 "$SOURCE_DIR/web/vendor/pdf.worker.mjs" /opt/pixiv-downloader/web/vendor/pdf.worker.mjs
install -o root -g root -m 0644 "$SOURCE_DIR/web/vendor/PDFJS-LICENSE.txt" /opt/pixiv-downloader/web/vendor/PDFJS-LICENSE.txt
if [ ! -e /etc/pixiv-downloader/config.json ] && [ ! -L /etc/pixiv-downloader/config.json ]; then
  install -o root -g root -m 0644 "$SOURCE_DIR/config.example.json" /etc/pixiv-downloader/config.json
fi
install -o root -g root -m 0644 "$SOURCE_DIR/pixiv-downloader.service" /etc/systemd/system/pixiv-downloader.service
install -o root -g root -m 0644 "$SOURCE_DIR/pixiv-downloader-login.service" /etc/systemd/system/pixiv-downloader-login.service
install -o root -g root -m 0644 "$SOURCE_DIR/pixiv-downloader-login.socket" /etc/systemd/system/pixiv-downloader-login.socket

if [ ! -s /etc/pixiv-downloader/api-token ]; then
  umask 0077
  python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > /etc/pixiv-downloader/api-token
fi
chown root:pixivdl /etc/pixiv-downloader/api-token
chmod 0640 /etc/pixiv-downloader/api-token

if [ ! -f /etc/pixiv-downloader/cookie.txt ]; then
  : > /etc/pixiv-downloader/cookie.txt
fi
chown root:pixivdl /etc/pixiv-downloader/cookie.txt
chmod 0640 /etc/pixiv-downloader/cookie.txt

if [ -f /etc/pixiv-downloader/console-auth.json ]; then
  chown root:pixivdl /etc/pixiv-downloader/console-auth.json
  chmod 0640 /etc/pixiv-downloader/console-auth.json
fi

if [ -r /etc/pixiv-proxy-state/state.env ]; then
  secret=$(sed -n 's/^MIHOMO_CONTROLLER_SECRET=//p' /etc/pixiv-proxy-state/state.env | head -n 1)
  if [ -n "$secret" ]; then
    umask 0077
    printf '%s\n' "MIHOMO_CONTROLLER_SECRET=$secret" > /etc/pixiv-downloader/service.env
    chown root:pixivdl /etc/pixiv-downloader/service.env
    chmod 0640 /etc/pixiv-downloader/service.env
  fi
fi

systemctl daemon-reload
systemctl enable pixiv-downloader.service >/dev/null
systemctl restart pixiv-downloader.service
