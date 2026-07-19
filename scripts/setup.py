#!/usr/bin/env python3
"""Cinema Manager 检索与推荐设置向导。"""

import getpass
import glob
import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.join(SCRIPT_DIR, "..")
CONFIG_PATH = os.path.join(SKILL_DIR, "config.json")
EXAMPLE_PATH = os.path.join(SKILL_DIR, "config.example.json")
PLUGINS_DIR = os.path.join(SCRIPT_DIR, "plugins")


def discover_plugins() -> list[dict]:
    """从插件目录发现可配置的内容源。"""
    plugins = []
    for path in sorted(glob.glob(os.path.join(PLUGINS_DIR, "*.py"))):
        name = os.path.basename(path).replace(".py", "")
        if name.startswith("_") or name in {"__init__", "example"}:
            continue
        try:
            spec = {}
            with open(path) as file:
                for line in file:
                    line = line.strip()
                    if line.startswith("name ="):
                        spec["name"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                    elif line.startswith("display_name ="):
                        spec["display_name"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                    elif line.startswith("requires_auth ="):
                        spec["requires_auth"] = "True" in line
                    elif line.startswith("url ="):
                        spec["url"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if len(spec) >= 3:
                        break
            spec.setdefault("name", name)
            spec.setdefault("display_name", name)
            spec.setdefault("requires_auth", False)
            spec.setdefault("url", "")
            plugins.append(spec)
        except Exception:
            plugins.append({"name": name, "display_name": name, "requires_auth": False, "url": ""})
    return plugins


def load_config() -> dict:
    for path in [CONFIG_PATH, EXAMPLE_PATH]:
        if os.path.exists(path):
            with open(path) as file:
                return json.load(file)
    return {"plugins": {}}


def save_config(config: dict):
    with open(CONFIG_PATH, "w") as file:
        json.dump(config, file, ensure_ascii=False, indent=2)
    print(f"\n✅ 配置已保存到 {CONFIG_PATH}")


def ask(prompt: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    value = input(f"{prompt}{hint}: ").strip()
    return value if value else default


def ask_secret(prompt: str, current: str = "") -> str:
    hint = "（已配置，回车保留）" if current else ""
    value = getpass.getpass(f"{prompt}{hint}: ").strip()
    return value if value else current


def main():
    print("=" * 50)
    print("🎬 Cinema Manager 检索与推荐设置")
    print("=" * 50)
    print("搜索只返回链接，不登录、转存或操作网盘。")

    config = load_config()
    config.setdefault("plugins", {})
    available_plugins = discover_plugins()

    print(f"\n🔍 发现 {len(available_plugins)} 个插件\n")
    if not available_plugins:
        print("未发现插件，请将合规插件放入 scripts/plugins/ 目录。")
    else:
        for index, plugin in enumerate(available_plugins, 1):
            url = f" {plugin['url']}" if plugin["url"] else ""
            print(f"  {index}. {plugin['display_name']}{url}")
        print()

        for plugin in available_plugins:
            plugin_config = config["plugins"].setdefault(plugin["name"], {})
            default = "y" if plugin_config.get("enabled", False) else "n"
            choice = ask(f"启用 {plugin['display_name']}？(y/n)", default)
            plugin_config["enabled"] = choice.lower() == "y"

    recommendation = config.setdefault("recommendation", {})
    has_keys = bool(
        recommendation.get("tmdb_api_key")
        and recommendation.get("omdb_api_key")
    )
    choice = ask("配置 TMDb + OMDb 电影推荐？(y/n)", "y" if has_keys else "n")
    if choice.lower() == "y":
        print("申请地址：TMDb https://www.themoviedb.org/settings/api")
        print("          OMDb https://www.omdbapi.com/apikey.aspx")
        recommendation["tmdb_api_key"] = ask_secret(
            "TMDb API Key",
            recommendation.get("tmdb_api_key", ""),
        )
        recommendation["omdb_api_key"] = ask_secret(
            "OMDb API Key",
            recommendation.get("omdb_api_key", ""),
        )
        recommendation.setdefault("language", "zh-CN")
        recommendation.setdefault("candidate_limit", 10)

    save_config(config)

    enabled = [name for name, value in config["plugins"].items() if value.get("enabled")]
    recommendation_ready = bool(
        (os.environ.get("TMDB_API_KEY") or recommendation.get("tmdb_api_key"))
        and (os.environ.get("OMDB_API_KEY") or recommendation.get("omdb_api_key"))
    )
    print(f"\n已启用插件：{', '.join(enabled) if enabled else '无'}")
    print(f"电影推荐：{'已配置' if recommendation_ready else '未配置'}")
    print("支持结果：百度网盘、迅雷和磁力链接")
    print("完成！可运行：python3 scripts/cinema.py search \"片名\"")
    print("            python3 scripts/cinema.py recommend --genre \"悬疑\"\n")


if __name__ == "__main__":
    main()
