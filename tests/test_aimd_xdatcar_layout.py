#!/usr/bin/env python3
"""
test_aimd_xdatcar_layout.py — AIMD 轨迹目录布局回归测试

用途:
  验证显式 XDATCAR 输入不会因错误推断体系名而覆盖其他体系的汇总结果。

基本用法:
  python3 -m unittest tests/test_aimd_xdatcar_layout.py -v

参数说明:
  无命令行参数；测试仅使用临时目录，不读写正式计算数据。
"""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
AIMD_SCRIPT_DIR = REPO_ROOT / "AIMD" / "scripts" / "MSD_RMSD"
AIMD_LIB_DIR = REPO_ROOT / "AIMD" / "scripts" / "lib"
sys.path.insert(0, str(AIMD_SCRIPT_DIR))
sys.path.insert(0, str(AIMD_LIB_DIR))

from extract_msd_flex import main as extract_main  # noqa: E402
from msd_common import system_dir_from_xdatcar  # noqa: E402
from xdatcar_msd_flex import main as combined_main  # noqa: E402


XDATCAR = """\
Layout regression
1.0
1.0 0.0 0.0
0.0 1.0 0.0
0.0 0.0 1.0
H
1
Direct configuration= 1
0.0 0.0 0.0
Direct configuration= 2
0.1 0.0 0.0
"""


class XdatcarLayoutTests(unittest.TestCase):
    """验证体系身份仅从规范的 <system>/AIMD/XDATCAR 布局解析。"""

    def test_canonical_layout_resolves_system_directory(self) -> None:
        """规范路径应解析为 AIMD 的上级体系目录。"""
        with tempfile.TemporaryDirectory() as tmp:
            system_dir = Path(tmp) / "Ba3AgH7"
            xdatcar = system_dir / "AIMD" / "XDATCAR"
            xdatcar.parent.mkdir(parents=True)
            xdatcar.touch()

            self.assertEqual(system_dir_from_xdatcar(xdatcar), system_dir)
            (xdatcar.parent / "nested").mkdir()
            dotted_path = xdatcar.parent / "nested" / ".." / "XDATCAR"
            self.assertEqual(system_dir_from_xdatcar(dotted_path), system_dir)

    def test_noncanonical_stage_paths_are_rejected_before_publish(self) -> None:
        """同名阶段目录不得被误作体系名并写入同一汇总文件。"""
        with tempfile.TemporaryDirectory() as tmp:
            work_root = Path(tmp)
            outputs = []
            for system_name in ("Ba3AgH7", "Ca2O"):
                xdatcar = work_root / system_name / "scf-MD" / "XDATCAR"
                xdatcar.parent.mkdir(parents=True)
                xdatcar.write_text(XDATCAR, encoding="utf-8")

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    status = extract_main(
                        [
                            str(xdatcar),
                            "--work-root",
                            str(work_root),
                            "--dt",
                            "1.0",
                        ]
                    )
                self.assertEqual(status, 1)
                outputs.append(output.getvalue())

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    status = combined_main(
                        [
                            str(xdatcar),
                            "--work-root",
                            str(work_root),
                            "--dt",
                            "1.0",
                            "--write-dat",
                            "--no-plot",
                        ]
                    )
                self.assertEqual(status, 1)
                outputs.append(output.getvalue())
                self.assertFalse((xdatcar.parent / "msd_data.dat").exists())

            self.assertTrue(all("must use" in output for output in outputs))
            self.assertFalse((work_root / "MSD_data_for_origin").exists())

    def test_noncanonical_symlink_cannot_bypass_layout_check(self) -> None:
        """符号链接目标的规范路径不得掩盖调用方传入的错误布局。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target" / "AIMD" / "XDATCAR"
            target.parent.mkdir(parents=True)
            target.touch()
            alias = root / "alias" / "scf-MD" / "XDATCAR"
            alias.parent.mkdir(parents=True)
            alias.symlink_to(target)

            with self.assertRaisesRegex(ValueError, "must use"):
                system_dir_from_xdatcar(alias)


if __name__ == "__main__":
    unittest.main()
