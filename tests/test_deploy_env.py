"""deploy.env 路径变量解析的回归测试。"""
from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_path_config(name: str, relative_path: str):
    """以独立模块名加载两个脚本包各自的 path_config。"""
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载模块: {relative_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VASP_CONFIG = load_path_config(
    "vasp_path_config_for_test", "vasp/scripts/lib/path_config.py"
)
AIMD_CONFIG = load_path_config(
    "aimd_path_config_for_test", "AIMD/scripts/lib/path_config.py"
)


class DeployEnvExpansionTests(unittest.TestCase):
    """确保 shell 风格路径不会被当作字面目录名。"""

    def test_vasp_expands_home_and_previously_loaded_variable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_file = root / "deploy.env"
            env_file.write_text(
                "export PROJECT_ROOT=$HOME/project\n"
                "export VASP_WORK_ROOT=${PROJECT_ROOT}/vasp\n",
                encoding="utf-8",
            )

            with patch.dict(os.environ, {"HOME": str(root)}, clear=True):
                VASP_CONFIG.load_deploy_env(env_file)
                expected = root / "project" / "vasp"
                self.assertEqual(os.environ["VASP_WORK_ROOT"], str(expected))
                self.assertEqual(VASP_CONFIG.resolve_work_root(), expected.resolve())

    def test_aimd_expands_home_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_file = root / "deploy.env"
            env_file.write_text(
                "export AIMD_WORK_ROOT=~/trajectories\n",
                encoding="utf-8",
            )

            with patch.dict(os.environ, {"HOME": str(root)}, clear=True):
                AIMD_CONFIG.load_deploy_env(env_file)
                expected = root / "trajectories"
                self.assertEqual(os.environ["AIMD_WORK_ROOT"], str(expected))
                self.assertEqual(AIMD_CONFIG.resolve_work_root(), expected.resolve())

    def test_unresolved_variable_fails_before_setting_work_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / "deploy.env"
            env_file.write_text(
                "export VASP_WORK_ROOT=$MISSING_BASE/vasp\n",
                encoding="utf-8",
            )

            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(ValueError, "MISSING_BASE"):
                    VASP_CONFIG.load_deploy_env(env_file)
                self.assertNotIn("VASP_WORK_ROOT", os.environ)


if __name__ == "__main__":
    unittest.main()
