# NOMAD · 我的信息助手

一个**零依赖、纯 Python 标准库**实现的个人信息与新闻聚合助手。它能从多个网站抓取信息，按你设定的人设（关注方向 / 关键词）筛选，把有用的推给你；同时提供本地全文搜索、语义搜索、收藏批注、手动录入，以及一个可安装到手机桌面的 PWA。

整个项目**不需要 pip 安装任何第三方包**，`python server.py` 即可运行。数据全部存在本地 `data/` 目录，谁运行就归谁所有。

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
- **多空间隔离**：通过 URL 参数 `?sid=xxx` 区分不同空间，每个空间有独立的人设、来源和数据，互不影响。

## 快速开始

需要 **Python 3.8+**（无需任何第三方库）。

```bash
git clone https://github.com/Ly3030-git/NOMAD-Info-Assistant.git
cd NOMAD-Info-Assistant
python server.py
```

然后浏览器打开 <http://127.0.0.1:8731> 。

Windows 用户也可以直接双击 `启动NOMAD.bat`。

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
├── 启动NOMAD.bat            # Windows 一键启动
├── 每日更新.bat             # Windows 每日抓取（配合任务计划程序）
├── make_assetlinks.py      # 从你的 APK 生成 TWA 域名验证文件（可选）
├── icon-*.png / icon.svg   # PWA 图标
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

默认本地运行只监听 `127.0.0.1`，出于安全考虑不对外网开放。部署到自有域名时需要显式指定监听地址，并补充允许的来源：

```bash
HOST=0.0.0.0 PORT=8731 EXTRA_ORIGINS=https://your-domain.example python server.py
```

- `PORT` 存在时程序会自动改绑 `0.0.0.0`，适配多数托管平台。
- `EXTRA_ORIGINS` 用于 put 你的域名加入写接口的来源白名单（逗号分隔可多个）。

**安全说明**：写接口的鉴权 token 在进程启动时随机生成，只注入到本机返回的 HTML 中；外部访客拿不到 token，无法篡改数据。公开部署时请务必通过 `EXTRA_ORIGINS` 限定来源。

## 多空间与分享

- 应用分享链接会给每位访客创建**独立的空间**，彼此看不到对方的数据。
- 空间码即 URL 里的 `sid`；「我的」页可复制自己空间的专属链接，用于换设备找回数据。
- 想彻底清空某个空间，删除 `data/spaces/<sid>/` 目录即可。

## 常见问题

- **启动后抓取不到内容？** 部分站点有反爬或需要联网，抓取失败不影响本地搜索与手动录入功能；可在「来源管理」里停用相应来源。
- **手机上怎么用？** 用手机浏览器打开部署地址 → 菜单里选「添加到主屏幕」，即可全屏使用。
- **数据会上传吗？** 不会。除主动配置的联网搜索 / 云端问询外，所有数据都留在你的设备上。

## 许可证

本项目采用 **GNU General Public License v3.0 (GPL-3.0)** 开源，详见 [LICENSE](LICENSE)。

这意味着：你可以自由使用、修改、分发本程序；若分发修改版，须同样以 GPL-3.0 开源并保留版权与许可证声明。

## 致谢

依赖仅 Python 标准库。可选联网功能基于 [Tavily](https://tavily.com) 与 WorkBuddy Cloud SDK，感谢这些服务提供能力。
