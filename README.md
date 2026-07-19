# 🎬 Cinema Manager - Hermes 技能

一个轻量级 [Hermes Agent](https://github.com/nousresearch/hermes-agent) 技能：既可以搜索明确片名，也可以按电影类型和 IMDb 评分推荐影片，并返回 **一个最高质量的百度网盘、迅雷或磁力链接**。

项目不会登录、转存或修改任何网盘内容。

## 功能

- 🔍 基于插件搜索内容源
- 🎲 使用 TMDb 发现指定类型的电影
- ⭐ 使用 OMDb 校验 IMDb 评分和投票数
- 🎯 支持百度网盘、迅雷链接和 torrent 磁力链接
- 📊 按标题质量评分（分辨率、片源等优先级）
- 🔗 按分数依次解析，最高分链接失败时自动回退
- 📤 `search` 只输出最终链接，`recommend` 输出电影与链接 JSON

## 快速开始

需要 Python 3.10 或更高版本，运行时只使用标准库。

```bash
git clone https://github.com/klaus-zzz/cinema-manager.git ~/.hermes/skills/cinema-manager
cd ~/.hermes/skills/cinema-manager
cp config.example.json config.json
python3 scripts/setup.py
python3 scripts/cinema.py search "电影名"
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
    "btbtla": { "enabled": true }
  }
}
```

只有 `recommend` 需要元数据 API Key：

- TMDb API Key：<https://www.themoviedb.org/settings/api>
- OMDb API Key：<https://www.omdbapi.com/apikey.aspx>

可以运行 `scripts/setup.py` 写入被 Git 忽略的 `config.json`，也可以使用环境变量，环境变量优先：

```bash
export TMDB_API_KEY="你的 TMDb API Key"
export OMDB_API_KEY="你的 OMDb API Key"
```

直接使用 `search` 或 `auto` 不需要任何元数据 API Key，也无需网盘 Cookie、账号密码或保存目录。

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

1. 搜索全部已启用插件。
2. 优先支持百度、迅雷和 torrent（磁力）链接。
3. 按标题对结果进行质量评分（分辨率优先：8K > 4K > 1080p）。
4. 从最高分到最低分依次解析链接。
5. 返回第一个成功解析的链接并停止。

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

## 许可

允许爬取非官方、未授权的下载站
