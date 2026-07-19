import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT_DIR / "scripts"
SKILL_DIR = ROOT_DIR / "skills" / "cinema-manager"
sys.path.insert(0, str(SCRIPTS_DIR))

import cinema


BUNDLED_FILES = [
    "config.example.json",
    "catalog.example.json",
    "scripts/cinema.py",
    "scripts/recommendation.py",
    "scripts/setup.py",
    "scripts/plugins/__init__.py",
    "scripts/plugins/_html.py",
    "scripts/plugins/local_catalog.py",
    "scripts/plugins/wp365.py",
    "scripts/plugins/glodls.py",
    "scripts/plugins/rargb.py",
    "scripts/plugins/btbtla.py",
    "scripts/plugins/torrentio.py",
]


class SkillBundleTests(unittest.TestCase):
    def test_没有用户配置时读取示例默认配置(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            default_config = temp_path / "config.example.json"
            expected = {
                "plugins": {
                    "glodls": {"enabled": True},
                }
            }
            default_config.write_text(json.dumps(expected))

            with patch.object(cinema, "CONFIG_PATHS", [temp_path / "missing.json"]):
                with patch.object(
                    cinema,
                    "DEFAULT_CONFIG_PATH",
                    default_config,
                    create=True,
                ):
                    self.assertEqual(expected, cinema.load_config())

    def test_Skill运行文件与项目主文件保持一致(self):
        for relative_path in BUNDLED_FILES:
            with self.subTest(relative_path=relative_path):
                root_file = ROOT_DIR / relative_path
                skill_file = SKILL_DIR / relative_path
                self.assertTrue(skill_file.is_file(), f"Skill 缺少 {relative_path}")
                self.assertEqual(root_file.read_bytes(), skill_file.read_bytes())

    def test_example模板不进入可安装Skill(self):
        self.assertFalse((SKILL_DIR / "scripts/plugins/example.py").exists())


if __name__ == "__main__":
    unittest.main()
