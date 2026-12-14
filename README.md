# NOMAD · 我的信息助手

一个**零依赖、纯 Python 标准库**实现的个人信息与新闻聚合助手，重点面向**手机上的便捷使用**。它能从多个网站抓取信息，按你设定的人设（关注方向 / 关键词）筛选，把有用的推给你；同时提供本地全文搜索、语义搜索、收藏批注、手动录入，以及可安装到手机桌面的 **PWA / 安卓 APK**。

整个项目**不需要 pip 安装任何第三方包**，`python server.py` 即可运行。**每位使用者的数据按设备独立隔离**，互不干扰——就像装了个 App，每个人都是自己的一份。

> ### ⬇️ 只想装到手机上？直接下载 APK
> **不要点 Code → Download ZIP**（那是源码包，会下载一堆代码文件）。
> 在本仓库文件列表里点 **`NOMAD.apk`** → 进入文件详情页 → 点 **Download raw file**（或点 Raw 后另存为），拿到的就是一个 15KB 的裸 APK，传到手机点开即可安装。详见下方[「② 直接安装 APK」](#-直接安装-apk安卓)。

## 📱 手机上怎么用（三种方式）

NOMAD 的前端是响应式网页，手机、平板、桌面都能用。要在手机上获得接近原生 App 的体验，有三种方式，按省事程度排列：

| 方式 | 适合谁 | 是否需要装东西 | 全屏无地址栏 | 数据是否独立 |
|---|---|---|---|---|
| **① 添加到主屏幕（PWA）** | 绝大多数人，最省事 | 不装 App，浏览器菜单点一下 | ✅ | ✅ 每人独立 |
| **② 直接装预编译 APK** | 想要真正 App 图标、安卓用户 | 装一个 15KB 的 APK | ✅ | ✅ 每人独立 |
| **③ 自己构建 APK** | 想用自己的服务器 / 改地址 | 装 + 自己打包 | ✅ | ✅ 每人独立 |

> **数据隔离是怎么做到的？** 每个设备/浏览器首次打开时，会在**本机**生成一个随机空间码（`sid`，存在 localStorage）。之后所有读写都带上它，服务端把数据存进各自独立的目录（`data/spaces/<sid>/`）。所以哪怕大家用的是同一个网址、同一个 APK，看到的数据也是完全分开的，谁也看不到谁的。想换设备找回自己的数据，用「我的」页复制的专属链接即可。

### ① 添加到主屏幕（推荐，零安装）

用手机浏览器打开部署好的网址 → 浏览器菜单里选「添加到主屏幕」/「安装应用」→ 桌面就多一个图标，点开全屏使用，没有地址栏。iOS Safari 和安卓 Chrome / Edge 都支持。

如果你只是想先体验，用这个公共演示入口即可（数据依然是按设备独立的）：

```
https://nomad-info-assistant.app.workbuddy.host/?sharecode=PAJSWASKS5
```

### ② 直接安装 APK（安卓）

仓库根目录提供了预编译的 [`NOMAD.apk`](NOMAD.apk)（约 15KB，一个全屏 WebView 外壳）。下载到手机直接安装，就有真正的 App 图标，打开全屏、无地址栏。

**怎么下载这个 APK（重要）：**

1. 打开本仓库页面，在文件列表里点 **`NOMAD.apk`**。
2. 进入文件详情页后，点右上角的 **Download raw file**（或点 **Raw** 后在页面里另存为）。
3. 得到的就是单独的 APK 文件，传到手机点开安装即可。

> ⚠️ **不要点绿色的 Code → Download ZIP**：那会把整个仓库源码打包下载，里面是一大堆代码文件，不是能装的 APK。

- 它默认打开的就是上面的公共入口，**装完即用**，不需要你配置服务器。
- 每个安装者首次打开都会生成自己的空间码，**数据各自独立**。
- 抓取、搜索、收藏、录入等功能与网页版完全一致。
- 安装时手机若提示"未知来源应用"，选择允许即可（APK 为自行编译签名，未上架应用商店）。

> 说明：APK 只是个"外壳"，页面和数据在服务端；它需要联网才能加载。如果你希望完全自主可控（自己的域名、自己的服务器），用方式 ③。

### ③ 自己构建 APK（可改服务器地址）

安卓工程源码在 [`NOMAD-android-github/android/`](NOMAD-android-github/android/) 目录，是一个极简的 WebView 壳（只有一个 `MainActivity.java`）。想改成自己的服务器：

1. 打开 `NOMAD-android-github/android/app/src/main/java/com/nomad/app/MainActivity.java`，把顶部 `HOME_URL` 和 `APP_HOST` 改成你自己的地址/域名。
2. 本地构建（需要 Android SDK + JDK 17 + Gradle 8.7）：

   ```bash
   cd NOMAD-android-github/android
   gradle assembleDebug
   # 产物：app/build/outputs/apk/debug/app-debug.apk
   ```

3. 若想用 GitHub Actions 自动构建：把仓库根目录的 `build-apk.yml` 移动到 `.github/workflows/build-apk.yml`，并将其中的 `working-directory` 与产物路径改为上面的实际目录，然后 fork 后手动触发 `Build NOMAD APK` 工作流（或打一个 `v*` 标签）。不做这一步也不影响使用——直接用预编译的 `NOMAD.apk` 即可。

## 界面预览

**桌面端 · 全部信息视图**（按来源分组、存入库 / 收藏 / 批注 / 搜索入口）：

![NOMAD 桌面端界面](screenshot.png)

**手机端 · 底部导航 + 信息流**（响应式布局，移动端一键存入库）：

![NOMAD 手机端界面](screenshot-mobile.png)

> 截图中的条目仅为演示用的通用示例，仓库不包含任何真实数据。

## 功能特性

- **多源抓取**：内置 GitHub Trending / 官方博客、arXiv、IEEE Spectrum、Nature、教育部等公开信息源；抓取结果自动去重、分类为「推荐 / 已过滤」。
- **人设筛选**：填写你的学校/专业和关心、忽略的关键词，只有匹配的内容才进推荐流。
- **本地全文搜索**：零依赖的加权打分搜索，支持关键词高亮与片段摘要，完全在本机运行，无需联网。
- **语义搜索**：TF-IDF + 余弦相似度 + 中文 bigram + 同义词归一，搜「AI」也能找到「人工智能」。
- **我的数据库**：抓取条目、推荐内容、联网搜索结果可一键「存入库」，集中查看、批注、搜索和导出，每日抓取不会覆盖。
- **收藏 / 批注 / 正文存档**：给任意条目加星标、写笔记、抓取并保存正文。
- **手动录入**：支持自己「记一条」，和抓取内容共用搜索、收藏、导出体系。
- **智能问询（可选）**：配置 Tavily 密钥后可联网搜索；配置 WorkBuddy Cloud 后可用大模型问答、把参考网站存入库、中文翻译。**不配置也能正常使用其余所有功能**。
- **导出**：按范围（全部 / 推荐 / 收藏 / 我的数据库）导出为 JSON 或 Markdown，含批注与翻译。
- **PWA / 添加到主屏幕**：提供 manifest 与 Service Worker，可在手机浏览器「添加到主屏幕」，像 App 一样全屏使用。
- **多空间隔离**：每位使用者按设备生成独立空间码，数据互不干扰；「我的」页可复制专属链接换设备找回。

## 快速开始（本地运行后端）

需要 **Python 3.8+**（无需任何第三方库）。

```bash
git clone https://github.com/Ly3030-git/NOMAD-Info-Assistant.git
cd NOMAD-Info-Assistant
python server.py
```

然后浏览器打开 <http://127.0.0.1:8731> 。Windows 用户也可以直接双击 `启动NOMAD.bat`。

要在手机上访问你自己运行的实例，需要把后端部署到一个手机能访问的 HTTPS 地址（见下方"部署"），或在局域网内用 `http://<电脑IP>:8731`（部分手机浏览功能会受限）。

首次运行时会自动在 `data/` 下生成默认的人设、信息源和空数据库。你可以在「我的 · 人设」里把自己的学校、专业、关注关键词填进去；在「来源管理」里增删信息源。

> 说明：仓库里**不包含**任何真实数据或密钥。抓取内容、个人设置都只存在你本机的 `data/` 目录，不会上传。

## 目录结构

```
.
├── core.py                 # 核心：抓取/解析/去重/筛选/SQLite/搜索/导出
├── server.py               # 本地 HTTP 服务与 API；写接口 token 鉴权
├── index.html              # 桌面与移动端界面（单文件前端）
├── sw.js                   # Service Worker（PWA 离线图标缓存）
├── manifest.json           # PWA 清单（分享码动态注入）
├── update.py               # 无界面增量抓取，供定时任务调用
├── NOMAD.apk               # 预编译安卓 APK（全屏 WebView 外壳，开箱即用）
├── NOMAD-android-github/   # 安卓工程源码（可改地址自行构建）
│   └── android/app/src/main/java/com/nomad/app/MainActivity.java  # 入口地址在这里改
├── build-apk.yml           # APK 自动构建工作流（放到 .github/workflows/ 后生效）
├── make_assetlinks.py      # 从你的 APK 生成 TWA 域名验证文件（可选）
├── icon-*.png / icon.svg   # PWA 图标
├── screenshot.png          # README 桌面端截图
├── screenshot-mobile.png   # README 手机端截图
├── cloud_config.example.json  # 云端配置示例（可选功能）
└── data/                   # 运行时生成，不入库：你的真实数据与密钥
```

## 可选功能配置

所有可选功能都**不配置也能用**，配置后才解锁对应能力。配置文件放在项目根目录，均已被 `.gitignore` 忽略，不会误提交。

### 1. 联网搜索（Tavily）

1. 到 [app.tavily.com](https://app.tavily.com) 注册，复制以 `tvly-` 开头的密钥。
2. 打开页面「智能问询」，在密钥输入框填入并保存。密钥保存在**本机服务端**，不经过浏览器、不写入仓库。

### 2. 云端大模型问答（WorkBuddy Cloud）

把 `cloud_config.example.json` 复制为 `cloud_config.json` 并填入你自己的配置：

```json
{
  "endpoint": "https://你的-cloud-服务地址",
  "publishableKey": "你的-publishable-key"
}
```

配置后「智能问询」会调用云端模型列表做问答。没有该文件时相关按钮会提示「云端配置未就绪」，其余功能不受影响。

### 3. Android TWA 全屏（可选）

如果你把页面打包成 Android TWA/APK，用 `make_assetlinks.py` 从你的 APK 生成域名验证文件：

```bash
python make_assetlinks.py your-app.apk com.example.package
```

生成的 `assetlinks.json` 放到网站 `/.well-known/assetlinks.json` 即可。该文件同样已被 git 忽略。

## 部署到服务器 / 域名

默认本地运行只监听 `127.0.0.1`，出于安全考虑不对外网开放。要让手机能随时访问（无论用 PWA 还是自建 APK），需部署到公网 HTTPS 地址，并显式指定监听地址与来源白名单：

```bash
HOST=0.0.0.0 PORT=8731 EXTRA_ORIGINS=https://your-domain.example python server.py
```

- `PORT` 存在时程序会自动改绑 `0.0.0.0`，适配多数托管平台。
- `EXTRA_ORIGINS` 用于把你的域名加入写接口的来源白名单（逗号分隔可多个）。
- 部署后用手机浏览器打开该地址 → 添加到主屏幕，或把地址填进 APK 的 `HOME_URL` 自行构建。

**安全说明**：写接口的鉴权 token 在进程启动时随机生成，只注入到本机返回的 HTML 中；外部访客拿不到 token，无法篡改数据。公开部署时请务必通过 `EXTRA_ORIGINS` 限定来源。每位访问者的数据仍按各自的 `sid` 隔离。

## 多空间与分享

- 应用分享链接会给每位访客创建**独立的空间**，彼此看不到对方的数据。
- 空间码即 URL 里的 `sid`，由每台设备首次访问时在本地生成；「我的」页可复制自己空间的专属链接，用于换设备找回数据。
- 想彻底清空某个空间，删除 `data/spaces/<sid>/` 目录即可。

## 常见问题

- **手机上怎么用？** 三种方式见文首「手机上怎么用」：最省事是浏览器「添加到主屏幕」；想要 App 图标就装 `NOMAD.apk`；要用自己的服务器就改 `NOMAD-android-github/android/` 里的地址自行构建。
- **APK 装了会不会和别人共用数据？** 不会。每个安装者首次打开都会生成自己的空间码，数据完全隔离，就像每人单独装了一份。
- **APK 为什么要联网？** 它是 WebView 外壳，页面和数据在服务端；断网时打不开内容，但纯网页版本地运行时离线搜索仍可用。
- **启动后抓取不到内容？** 部分站点有反爬或需要联网，抓取失败不影响本地搜索与手动录入功能；可在「来源管理」里停用相应来源。
- **数据会上传吗？** 除主动配置的联网搜索 / 云端问询外，所有个人数据留在你自己的空间目录里；不会自动外传。

## 贡献指南

欢迎提交 Issue 与 Pull Request。为了让这个零依赖项目保持简单可维护，请遵循以下几点：

### 提 Issue

- **Bug**：说明你做了什么、期望发生什么、实际发生了什么，并附上 Python 版本、操作系统与浏览器信息（手机问题请附机型与系统版本）。
- **功能建议**：描述你想解决的实际问题，而不只是想要的功能，方便讨论更合适的做法。
- 提交前先搜索已有 Issue，避免重复。

### 提 Pull Request

1. Fork 本仓库，从 `main` 分支切出一个新分支（如 `feat/xxx`、`fix/xxx`）。
2. **保持零依赖**：不要引入需要 `pip install` 的第三方包，也不要引入前端框架或 CDN 依赖；新增能力优先用 Python 标准库和原生浏览器 API 实现。
3. 小步提交，每个 PR 只做一件事；提交信息写清楚改了什么、为什么。
4. 涉及用户数据的改动，默认遵循「数据只留在用户本机/各自空间」原则，不新增任何上传行为。
5. 新增信息源请遵守目标网站的访问规则，不要写绕过反爬的逻辑。

### 提交前自检

```bash
python -m py_compile core.py server.py update.py
python server.py   # 打开 http://127.0.0.1:8731 手动验证受影响的页面与接口
```

同时确认：

- [ ] 没有把 `data/`、`local.properties`、`cloud_config.json`、`assetlinks.json`、密钥或真实数据加入提交
- [ ] README / 注释使用中文，描述准确
- [ ] 移动端改动在手机尺寸下也检查过（可参照 `screenshot-mobile.png`）
- [ ] 安卓工程改动没有把任何个人服务器地址 / 分享码写死（入口地址应可在 `MainActivity.java` 顶部配置）

### 行为准则

尊重彼此，就事论事。维护者保留对 PR 的最终决定权，可能会要求调整或拒绝不符合项目定位的改动。

## 许可证

本项目采用 **GNU General Public License v3.0 (GPL-3.0)** 开源，详见 [LICENSE](LICENSE)。

这意味着：你可以自由使用、修改、分发本程序；若分发修改版，须同样以 GPL-3.0 开源并保留版权与许可证声明。

## 致谢

依赖仅 Python 标准库。可选联网功能基于 [Tavily](https://tavily.com) 与 WorkBuddy Cloud SDK，感谢这些服务提供能力。
