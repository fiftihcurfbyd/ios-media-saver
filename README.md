# 抖音小红书存相册开发项目

当前版本 v5，2026-09-30。包含实际服务源码、完整解析依赖源码、快捷指令生成及签名工具、已签名指令、部署配置和 Git 历史。

## 换电脑继续开发

安装 Python 3.10+ 和 Git，解压项目。在项目目录执行：

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python init_config.py
python -m uvicorn app:app --host 127.0.0.1 --port 8777
```

新生成的 config.json 仅用于新开发环境，不会覆盖线上服务器配置。可以在本机 /health 验证服务；/parse 需要 X-API-Key 请求头及 JSON text 字段。

修改 build_shortcut.py 的服务器地址后，执行 `python build_shortcut.py --sign`，产物在 dist/。签名依赖第三方 HubSign 网络服务；占位配置码在安装时填写，签名文件没有真实密钥。

## 线上部署

当前目录 /home/admin/media-saver，服务 media-saver，监听 127.0.0.1:8777，由 nginx /media-saver/ 代理。更新 app.py、install.html 或 parser-core 后执行 `sudo systemctl restart media-saver`；更新指令只替换 media-saver.shortcut。部署模板在 deploy/。

实际 config.json 和 SSH 私钥未包含在项目中。换电脑部署需要独立 SSH 登录权限；从阿里云 Workbench 添加新电脑公钥。线上 config.json 必须保留，否则已有指令和下载签名失效。

## 已知验证范围

四类样本（抖音视频/图文、小红书视频/图文）在服务器下载共 27 个媒体文件并验证格式。v5 修复固定英文相册名；没有 iPhone 真机成功保存的确认，不能标为完整验收。历史问题：URL 变量序列化、POST 分享文本、空错误值分支、相册本地化。

## 来源

解析核心 ucmao/media-parser，MIT，基准提交 48ac2b915e4a8df73c8faa54797b5d5b0e0a648c；签名工具 wynx1123/shortcut-signer，许可证见 shortcut-signer/LICENSE。解析核心许可证见 parser-core/LICENSE。

开发仓库位于 GitHub 私有仓库 fiftihcurfbyd/ios-media-saver；阿里云服务器继续运行解析服务，并保留一份早期源码快照。后续开发以 GitHub main 为准。

## 在多台电脑同步开发

登录你的 GitHub 账号后直接克隆：

```sh
git clone https://github.com/fiftihcurfbyd/ios-media-saver.git
cd media-saver-project
# 修改后
git add .
git commit -m "Describe changes"
git push origin main
# 其他电脑更新
git pull --ff-only
```

没有 GitHub Git 登录时，下载源码 ZIP；也可下载 bundle 后执行 `git clone media-saver-project.bundle media-saver-project`，再用 `git remote set-url origin https://github.com/fiftihcurfbyd/ios-media-saver.git` 连接云仓库。源码 ZIP 是当前快照，后续提交以 Git 仓库为准。

## Codex 继续开发

在另一台电脑登录同一 GitHub 账号，克隆本仓库并在 Codex 打开目录即可。若使用 Codex 云端任务，在其 GitHub 仓库选择中授权并选择本仓库；仓库已上传不代表云端环境已自动创建。云端环境安装命令为 `pip install -r requirements.txt`，开发配置用 `python init_config.py` 生成。线上 SSH 权限及配置码需要另外配置，不在仓库中。
