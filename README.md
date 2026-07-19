# 🎬 Cinema Manager - Hermes 技能

一个轻量级 [Hermes Agent](https://github.com/nousresearch/hermes-agent) 技能：搜索已配置的内容源，并且只返回 **一个综合质量最高的百度网盘或迅雷链接**。

项目不会登录、转存或修改任何网盘内容。

## 功能

- 🔍 基于插件搜索内容源
- 🎯 只接受 `baidu` 和 `xunlei` 结果
- 📊 按分辨率、片源、HDR、音频、编码和字幕综合评分
- 🔗 按分数依次解析，最高分链接失败时自动回退
- 📤 标准输出只包含最终链接，诊断信息写入标准错误

## 快速开始

需要 Python 3.10 或更高版本，运行时只使用标准库。

```bash
git clone https://github.com/klaus-zzz/cinema-manager.git ~/.hermes/skills/cinema-manager
cd ~/.hermes/skills/cinema-manager
cp config.example.json config.json
python3 scripts/setup.py
python3 scripts/cinema.py search "电影名"
```

成功时只输出一行：

```text
https://pan.baidu.com/s/example
```

## 使用方法

```bash
python3 scripts/cinema.py search "电影名"  # 返回一个最高质量链接
python3 scripts/cinema.py auto "电影名"    # 兼容旧命令，行为与 search 相同
python3 scripts/cinema.py plugins          # 查看已启用插件
python3 scripts/setup.py                   # 配置插件
```

`search` 和 `auto` 都是只读检索，不会登录或操作百度网盘、迅雷。

## 配置

```json
{
  "plugins": {
    "local_catalog": {
      "enabled": true,
      "path": "catalog.json"
    },
    "wp365": { "enabled": false },
    "example": { "enabled": false }
  }
}
```

不再需要网盘 Cookie、账号密码、保存目录或元数据 API Key。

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

1. 搜索全部已启用插件。
2. 丢弃来源不是 `baidu` 或 `xunlei` 的结果。
3. 按下表对标题进行综合评分。
4. 从最高分到最低分依次解析链接。
5. 返回第一个成功解析的链接并停止。

| 因素 | 最佳 | 最低识别项 |
|---|---|---|
| 分辨率 | 4320p/8K (+120)、2160p/4K/UHD (+100) | 480p (+5) |
| 片源 | BluRay (+90)、REMUX (+85) | CAM (+5) |
| HDR | Dolby Vision (+30) | HDR (+15) |
| 音频 | Atmos (+15) | AAC (+2) |
| 编码 | H.265/HEVC/x265 (+10) | H.264/x264 (+5) |
| 字幕 | 包含 (+5) | 无 (0) |

评分只分析搜索结果标题，不会读取真实视频流，因此无法识别标题虚标。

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

`ResourceResult.source` 必须是 `baidu` 或 `xunlei`。然后在 `config.json` 中启用插件，或重新运行 `scripts/setup.py`。

## 测试

```bash
uv run --no-project python -m unittest discover -s tests -v
```

## 许可

允许爬取非官方、未授权的下载站
