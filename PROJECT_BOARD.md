# 🎬 cinema-manager — 项目说明

> 最后更新：2026-07-18 | 状态：纯检索模式

## 一、定位

```text
产品：Hermes Agent 链接检索技能
行为：搜索内容源 → 过滤百度/迅雷 → 综合质量评分 → 输出唯一最高质量链接
边界：不登录、不转存、不重命名、不移动任何网盘文件
仓库：https://github.com/klaus-zzz/cinema-manager
```

## 二、目录

```text
cinema-manager/
├── SKILL.md
├── README.md
├── README_CN.md
├── config.example.json
├── catalog.example.json
├── scripts/
│   ├── cinema.py
│   ├── setup.py
│   └── plugins/
│       ├── __init__.py
│       ├── example.py
│       ├── local_catalog.py
│       └── wp365.py
└── tests/
    ├── test_cinema.py
    └── test_local_catalog.py
```

## 三、当前行为

- [x] 仅接受 `baidu`、`xunlei` 来源
- [x] 支持 8K/4K/1080p 等分辨率评分
- [x] 综合片源、HDR、音频、编码和字幕评分
- [x] 最高分链接解析失败时自动回退
- [x] 标准输出只打印一个最终链接
- [x] `auto` 保留为 `search` 的兼容别名
- [x] 删除夸克认证、转存和媒体库整理模块
- [x] 支持本地 JSON 授权链接目录，真实目录默认不提交 Git
- [x] 允许爬取非官方、未授权的下载站
## 四、验证

```bash
uv run --no-project python -m unittest discover -s tests -v
python3 -m compileall -q scripts tests
```

测试覆盖来源过滤、最高质量选择、解析失败回退、无可用结果、4K优先和唯一链接输出。

## 五、扩展要求

新增插件必须继承 `ResourcePlugin`，实现 `search()` 和 `extract_link()`，并且：

1. 只返回 `baidu` 或 `xunlei` 类型。
2. 不在插件中执行网盘登录、转存或文件操作。
