#!/usr/bin/env python3
"""Cinema Manager - 搜索并输出最高质量的百度网盘或迅雷链接。

Usage:
    cinema.py search <query>    搜索并输出一个最高质量链接
    cinema.py auto <query>      search 的兼容别名
    cinema.py plugins           列出已启用插件
"""

import importlib
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from plugins import ResourcePlugin, ResourceResult

CONFIG_PATHS = [
    SCRIPT_DIR.parent / "config.json",
    Path.home() / ".cinema-manager" / "config.json",
]

def load_config() -> dict:
    for path in CONFIG_PATHS:
        if path.exists():
            with open(path) as f:
                return json.load(f)
    return {}

def load_plugins(config: dict) -> list[ResourcePlugin]:
    plugins = []
    plugin_configs = config.get("plugins", {})
    plugin_dir = SCRIPT_DIR / "plugins"

    for file in sorted(plugin_dir.glob("*.py")):
        if file.name.startswith("_"):
            continue
        module_name = file.stem
        plugin_config = plugin_configs.get(module_name, {})
        if not plugin_config.get("enabled", False):
            continue
        try:
            with redirect_stdout(sys.stderr):
                module = importlib.import_module(f"plugins.{module_name}")
                if hasattr(module, "Plugin"):
                    plugins.append(module.Plugin(config=plugin_config))
        except Exception as e:
            print(f"⚠️ 加载插件 {module_name} 失败：{e}", file=sys.stderr)
    return plugins

def _score_title(title: str) -> int:
    score = 0
    t = title.lower()
    if re.search(r'(8k|4320p)', t): score += 120
    elif re.search(r'(4k|2160p|uhd)', t): score += 100
    elif '1080p' in t: score += 50
    return score

def find_best_download(query: str, config: dict):
    plugins = load_plugins(config)
    candidates = []
    for plugin in plugins:
        try:
            results = plugin.search(query)
            for r in results:
                if r.source in ("baidu", "xunlei", "torrent"):
                    score = _score_title(r.title)
                    candidates.append((score, r, plugin))
        except Exception:
            pass
    candidates.sort(reverse=True)
    for _, r, plugin in candidates:
        try:
            link = plugin.extract_link(r)
            if link and ('pan.baidu.com' in link or 'pan.xunlei.com' in link or link.startswith('magnet:')):
                print(link)
                return link
        except Exception:
            pass
    print("未找到可用链接", file=sys.stderr)
    return None

def main():
    if len(sys.argv) < 2:
        print("Usage: cinema.py search <query>")
        sys.exit(1)
    config = load_config()
    cmd = sys.argv[1]
    query = " ".join(sys.argv[2:])
    if cmd in ("search", "auto") and query:
        find_best_download(query, config)

if __name__ == "__main__":
    main()