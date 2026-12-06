# PixD · PX Archive

PixD 是面向 Raspberry Pi 的自托管 Pixiv 下载与阅读服务。输入作品链接或数字 ID，即可把插画、漫画原图按页序下载，并合成为 PDF。已下载的作品和上传的 PDF 可以在浏览器中阅读。

- 书架展示封面、作者和页数，支持搜索、按添加时间排序，以及多标签包含和排除筛选。
- 支持批量拖入 PDF、在线阅读与缩放、删除和回收站。
- 可从页面顶部打开 Pixiv 官网登录窗口。会话由服务器验证并保存，支持手动刷新状态。

## 安装

已验证的部署环境为 Raspberry Pi 4B 和 64 位 Debian 12。服务器需有可访问 Pixiv 的本地 HTTP 代理。示例使用 `127.0.0.1:7890`，可在配置文件中按实际代理设置修改。

```sh
sudo apt-get install -y python3-img2pdf poppler-utils
sudo sh install.sh
```

首次安装会创建服务账户、示例配置和 API 令牌。配置文件位于 `/etc/pixiv-downloader/config.json`。安装后设置自己的控制台账号和至少 10 个字符的密码，下方以 `admin` 为例。在 Bash 中运行这段命令。

```bash
read -rsp 'PixD 控制台密码: ' PIXD_CONSOLE_PASSWORD
printf '\n'
printf '%s' "$PIXD_CONSOLE_PASSWORD" | sudo /usr/bin/python3 /opt/pixiv-downloader/pixiv_downloader.py \
  --set-console-credentials-stdin admin
unset PIXD_CONSOLE_PASSWORD
sudo chown root:pixivdl /etc/pixiv-downloader/console-auth.json
sudo systemctl restart pixiv-downloader.service
```

在可信局域网内访问 `http://<服务器地址>:8766/`。也可用 Tailscale Serve 的私网 TCP 转发接入，把自选端口指向 `127.0.0.1:8766`。域名入口可使用服务器主机名或该主机名的 `.local` 地址。`GET /healthz` 返回服务版本和队列状态。

## 启用 Pixiv 登录窗口

这个功能使用独立的 Playwright 和 Chromium。安装包和浏览器二进制之后，启动已安装的 systemd 套接字。

```sh
sudo apt-get install -y python3-venv
sudo python3 -m venv /opt/pixiv-login-venv
sudo /opt/pixiv-login-venv/bin/python -m pip install playwright==1.65.3
sudo env PLAYWRIGHT_BROWSERS_PATH=/opt/pixiv-login-browsers \
  /opt/pixiv-login-venv/bin/python -m playwright install --with-deps --no-shell chromium
sudo systemctl daemon-reload
sudo systemctl enable --now pixiv-downloader-login.socket
```

1. 登录控制台，点击页面顶部的「Pixiv 登录」。
2. 在窗口里完成 Pixiv 官网登录和要求的验证。手机可以先选中网页输入框，再用「键盘」按钮输入。
3. 登录成功后，服务会使用已验证的会话下载作品。打开「操作栏 → Pixiv 会话 → 刷新登录状态」可重新验证现有会话。

临时 Chromium 使用同一台服务器上的 HTTP 代理。会话保存在独立凭据目录 `/var/lib/pixiv-downloader-credentials/`，密码和验证码只在本次登录中转发。失败或取消时仍保留原有会话。

## 数据与升级

在页面顶部点「下载备份」可保存 ZIP。压缩包内的 `downloads/` 保留书架和回收站的目录结构，包含原图、PDF、动图和作品元数据。`library-tags.json` 保存标签名称、顺序以及作品对应关系。备份按文件读取并直接传给浏览器，无需在服务器上保存整份 ZIP。

操作栏的「作品书架」状态卡显示作品数量和占用空间，例如 `338/22.8GB`。占用空间合计当前书架作品的原图、PDF、动图和作品元数据。

备份的文件在导出过程中发生变化时，浏览器会报告下载中断。可等相关操作完成后重新下载。任务记录、封面缓存、服务配置和登录凭据保存在各自的服务器目录中。

| 内容 | 系统默认位置 |
| --- | --- |
| 代码和网页 | `/opt/pixiv-downloader/` |
| 配置和控制台认证 | `/etc/pixiv-downloader/` |
| 任务、标签和缓存 | `/var/lib/pixiv-downloader/` |
| 原图、PDF 和回收站 | `/srv/pixiv-downloader/downloads/` |
| 已验证的 Pixiv 会话 | `/var/lib/pixiv-downloader-credentials/` |

升级前备份数据和配置。发布程序、网页及这一版本需要的 systemd 文件时，保留原有数据目录。旧版单文件夹目录首次迁移时会生成多标签目录，原文件继续保留。示例配置也支持选配现有的 Mihomo 控制接口和代理状态服务。

## 开发与依赖

本地测试使用临时数据目录。安装 Pillow 与 Poppler 工具后，运行 `python3 -m unittest discover -s tests`。前端为原生 HTML、CSS 和 JavaScript，启动服务即可预览。

浏览器 PDF 阅读使用 PDF.js 6.3.289。其来源和 Apache-2.0 许可见 [PDF.js 依赖说明](web/vendor/README.md) 和 [许可证](web/vendor/PDFJS-LICENSE.txt)。
