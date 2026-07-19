# Cinema

一个轻量级技能：既可以搜索明确片名，也可以按电影类型和 IMDb 评分推荐影片，并返回 **一个最高质量的百度网盘、迅雷或磁力链接**。

项目不会登录、转存或修改任何网盘内容。

## 功能

- 🔍 基于插件搜索内容源
- 🎲 使用 TMDb 发现指定类型的电影
- ⭐ 使用 OMDb 校验 IMDb 评分和投票数
- 🎯 支持百度网盘、迅雷链接和 torrent 磁力链接
- 🌐 匿名查询 Torrentio，并根据电影 IMDb ID 构造合法 BTIH magnet
- 📊 按标题质量评分（分辨率、片源等优先级）
- 🔗 按分数依次解析，最高分链接失败时自动回退
- 📤 `search` 只输出最终链接，`recommend` 输出电影与链接 JSON

## 作为 Agent Skill 安装

仓库内的 `skills/cinema-manager` 是自包含 Skill。项目级安装：

```bash
npx skills add https://github.com/klaus-zzz/cinema.git --full-depth --skill cinema-manager -y
```

全局安装：

```bash
npx skills add https://github.com/klaus-zzz/cinema.git --full-depth --skill cinema-manager -y -g
```

安装后明确片名搜索可直接使用默认配置，无需元数据 Key；配置 `TMDB_API_KEY` 后，中文片名还会解析为 IMDb ID 并查询 Torrentio。电影推荐需要同时设置 `TMDB_API_KEY` 和 `OMDB_API_KEY`。

## 手动运行

需要 Python 3.10 或更高版本，运行时只使用标准库。

```bash
git clone https://github.com/klaus-zzz/cinema.git
cd cinema
python3 scripts/cinema.py search "电影名"
```

如需修改默认插件或持久保存推荐 Key，可复制配置或运行设置向导：

```bash
cp config.example.json config.json
python3 scripts/setup.py
```

`search` 成功时只输出一行：

```text
https://pan.baidu.com/s/example
```

## 使用方法

```bash
python3 scripts/cinema.py search "电影名"  # 返回一个最高质量链接
python3 scripts/cinema.py auto "电影名"    # 兼容旧命令，行为与 search 相同
python3 scripts/cinema.py recommend --genre "悬疑" --min-rating 8 --min-votes 10000
python3 scripts/cinema.py plugins          # 查看已启用插件
python3 scripts/setup.py                   # 配置插件和推荐 API Key
```

`recommend` 先由 TMDb 按类型发现电影，再由 OMDb 校验 IMDb 评分和投票数，最后按排名逐部搜索资源，直到找到一部有可用链接的影片。成功时输出 JSON：

```json
{
  "title": "示例电影",
  "original_title": "Example Movie",
  "year": "2024",
  "imdb_id": "tt1234567",
  "imdb_rating": 8.2,
  "imdb_votes": 120000,
  "genre": "Drama, Mystery",
  "url": "https://pan.baidu.com/s/example",
  "source": "baidu",
  "site": "local_catalog"
}
```

`search`、`auto` 和 `recommend` 都是只读检索，不会登录或操作网盘。

## 配置

```json
{
  "recommendation": {
    "tmdb_api_key": "",
    "omdb_api_key": "",
    "language": "zh-CN",
    "candidate_limit": 10
  },
  "plugins": {
    "local_catalog": { "enabled": false, "path": "catalog.json" },
    "wp365": { "enabled": true },
    "glodls": { "enabled": true },
    "rargb": { "enabled": true },
    "btbtla": { "enabled": true },
    "torrentio": { "enabled": true }
  }
}
```

`recommend` 需要同时配置 TMDb 与 OMDb；`search` 和 `auto` 在没有元数据 Key 时仍会使用其他已启用来源。若希望中文片名搜索也查询 Torrentio，需要配置 TMDb 以解析电影 IMDb ID：

- TMDb API Key：<https://www.themoviedb.org/settings/api>
- OMDb API Key：<https://www.omdbapi.com/apikey.aspx>

可以运行 `scripts/setup.py` 写入被 Git 忽略的 `config.json`，也可以使用环境变量，环境变量优先：

```bash
export TMDB_API_KEY="你的 TMDb API Key"
export OMDB_API_KEY="你的 OMDb API Key"
```

直接使用 `search` 或 `auto` 不需要任何元数据 API Key，也无需网盘 Cookie、账号密码或保存目录。

## Torrentio 配置

默认配置匿名调用 `https://torrentio.strem.fun`，只接受带合法 40 位十六进制 `infoHash` 的电影 torrent，并忽略 debrid 直链。可在 <https://torrentio.strem.fun/configure> 选择内容提供方、画质和排序后，将生成的 `manifest.json` 或 `stremio://` 地址写入私有 `config.json`：

```json
{
  "plugins": {
    "torrentio": {
      "enabled": true,
      "addon_url": "https://torrentio.strem.fun/你的匿名配置/manifest.json"
    }
  }
}
```

不要在仓库配置、日志或分享的 URL 中加入 Real-Debrid、AllDebrid 等服务的 API Key。插件不会输出自定义 Addon URL 或上游异常内容。

## 本地授权链接目录

复制示例并填写你有权访问、索引和分享的百度或迅雷链接：

```bash
cp catalog.example.json catalog.json
```

`catalog.json` 格式：

```json
[
  {
    "title": "示例影片 2160p BluRay Dolby Vision H.265",
    "source": "xunlei",
    "url": "https://pan.xunlei.com/s/替换为你的授权链接"
  },
  {
    "title": "示例影片 1080p WEB-DL",
    "source": "baidu",
    "url": "https://pan.baidu.com/s/替换为你的授权链接"
  }
]
```

实际 `catalog.json` 已被 `.gitignore` 排除，避免私人分享链接进入 Git。

## 选择逻辑

明确片名搜索：

1. 若配置了 TMDb，将电影片名解析为 IMDb ID，供 Torrentio 查询；失败时不影响其他来源。
2. 搜索全部已启用插件。
3. 优先支持百度、迅雷和 torrent（磁力）链接。
4. 按标题对结果进行质量评分（分辨率优先：8K > 4K > 1080p）；同等质量评分时，按可解析的片源大小从大到小排序。
5. 从最高分到最低分依次解析链接。
6. 返回第一个成功解析的链接并停止。

电影推荐：

1. 从 TMDb 官方电影类型列表解析类型 ID。
2. 使用 TMDb Discover 按类型获取候选，不把 IMDb 阈值误用于 TMDb 评分。
3. 使用 OMDb 剔除 IMDb 评分或投票数不足的候选并排序。
4. 对每部候选依次尝试“片名 + 年份”和纯片名，再按排名回退到下一部电影。

## 添加内容源

复制模板：

```bash
cp scripts/plugins/example.py scripts/plugins/your_source.py
```

实现：

```python
class Plugin(ResourcePlugin):
    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        ...

    def extract_link(self, resource: ResourceResult) -> str | None:
        ...
```

`ResourceResult.source` 支持 `baidu`、`xunlei` 或 `torrent`（磁力链接）。然后在 `config.json` 中启用插件，或重新运行 `scripts/setup.py`。

## 测试

```bash
uv run --no-project python -m unittest discover -s tests -v
```

## 使用边界

仅用于搜索和访问你有权使用、索引或分享的内容。请遵守内容来源、网盘服务和所在地区的法律及服务条款；不要使用本项目绕过访问控制或传播未获授权的内容。
