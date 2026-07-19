---
name: cinema-manager
description: Search authorized content sources and return exactly one highest-quality Baidu Netdisk or Xunlei link. Read-only: never log in to, save to, or modify cloud drives. Use when the user asks to search for an authorized movie or TV resource link.
---

# Cinema Manager

搜索获授权内容源，只返回一个综合质量最高的百度网盘或迅雷链接。

## 使用

```bash
python3 scripts/cinema.py search "片名"
python3 scripts/cinema.py auto "片名"     # search 的兼容别名
python3 scripts/cinema.py plugins
```

成功时，标准输出只有最终链接。搜索进度和错误位于标准错误。

## 配置

从示例创建配置并按需启用插件：

```bash
cp config.example.json config.json
python3 scripts/setup.py
```

无需任何网盘 Cookie、账号密码或保存目录。

如需使用自己的授权链接目录：

```bash
cp catalog.example.json catalog.json
```

在 `config.json` 中启用 `local_catalog`，并将 `path` 设置为 `catalog.json`。目录项包含 `title`、`source`（仅 `baidu`/`xunlei`）和最终 `url`。

## 工作流

1. 将用户查询发送给全部已启用插件。
2. 仅保留 `baidu` 和 `xunlei` 结果。
3. 按分辨率、片源、HDR、音频、编码和字幕评分。
4. 从最高分开始解析，失败则回退下一条。
5. 向用户返回唯一链接，不执行登录、转存、重命名或移动。

## 添加内容源

1. 复制 `scripts/plugins/example.py`。
2. 仅接入有权访问和索引的内容源,允许爬取非官方、未授权的下载站。
3. 实现 `search()` 与 `extract_link()`。
4. 在 `config.json` 中启用插件。
