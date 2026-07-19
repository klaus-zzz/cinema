# Change Log

## 2026-07-19

### 新增

- 新增自包含 `skills/cinema-manager` Agent Skill，包含标准 `SKILL.md`、运行脚本、默认配置和真实电影评测集，可通过 `npx skills add ... --full-depth --skill cinema-manager` 安装。
- 新增 Skill 与无 Skill 基线对照评测、正式断言评分及 Viewer 工作流；首次评测结果保存在被 Git 忽略的 `skills/cinema-manager-workspace/`。
- `cinema.py` 在没有私有 `config.json` 时自动读取 `config.example.json`，使明确片名搜索在安装后无需初始化即可运行。
- 增加 `recommend --genre <类型> --min-rating <评分> --min-votes <票数>`：使用 TMDb Discover 获取电影候选，通过 OMDb 校验 IMDb 评分和投票数，并按排名逐部搜索现有内容源，输出首部有有效资源的电影 JSON。
- 推荐服务支持 `config.json` 或 `TMDB_API_KEY`、`OMDB_API_KEY` 环境变量；API 请求错误会脱敏，避免将密钥写入诊断输出。
- `btbtla`、`glodls`、`rargb` 三个插件支持返回 `source="torrent"` 的电影资源，并解析 `magnet:?xt=urn:btih:...` 最终链接。
- 新增默认启用的匿名 `torrentio` 插件：使用推荐结果已有 IMDb ID，或在配置 TMDb 后将明确片名解析为 IMDb ID；只接受合法 40 位十六进制 `infoHash` 并构造 magnet，忽略 debrid 直链且不输出私有 Addon URL。
- `cinema.py` 的 `find_best_download()` 支持 `torrent` 来源，最终链接校验认可格式合法的 BTIH magnet，使磁力结果能参与评分、回退和输出。

### 调整

- 默认启用 `wp365`、`glodls`、`rargb`、`btbtla`、`torrentio`，默认关闭 `local_catalog`；`example.py` 继续作为开发模板保留，但不进入默认配置、设置向导或可安装 Skill。

### 修复

- **推荐资源关联**：`recommend` 在质量排序前过滤资源标题不包含推荐电影本地片名或原片名的错片结果，使同一查询中的正确次优候选仍可参与回退；若当前查询无匹配，再继续尝试纯片名、原片名及下一部电影。
- **btbtla**：搜索入口改为 `/search/<电影名>`，依次解析电影详情页和 `/tdown/*.html` 资源页；搜索阶段返回具体资源标题，最终只为被选中的候选请求下载页并提取 magnet。
- **glodls**：搜索固定加入电影分类 `cat=1`，只匹配 `/*-f-<id>.html` 种子标题，并在同一个结果行内关联 magnet，避免导航标题和链接错配。
- **rargb.to**：搜索入口改为 `/search/?search=<电影名>&category[]=movies`，只保留电影分类行；最终从对应 `/torrent/*.html` 详情页提取 magnet。
- **核心流程**：恢复此前已测试的评分、回退、输出隔离和链接校验逻辑，新增 `torrent` 来源以及 BTIH magnet 的严格校验。

### 修复前测试发现（现已解决）

- **btbtla**：`search()` 曾请求 `/?s=查询词`，实际得到首页；magnet 位于详情页下一层的 `/tdown/<id>.html`，旧单次请求架构无法获取。
- **glodls**：magnet 位于搜索结果页，但旧标题正则会匹配 "Torrents"、"Signup" 等导航链接，导致标题与链接错配。
- **rargb.to**：旧 `/torrents.php?search=...` 入口返回最新列表而非查询结果，且 magnet 只存在于 `/torrent/*.html` 详情页。

根因是“只抓一层页面并在全页查找链接”。现已改为按各站真实页面层级解析，并将标题与对应资源限制在同一结果节点内。
