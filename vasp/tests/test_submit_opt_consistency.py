#!/usr/bin/env python3
"""
test_submit_opt_consistency.py — opt 作业提交前的元素一致性回归测试。

用途:
  验证 submit_opt 在 POSCAR 与 POTCAR 元素顺序不一致时拒绝调用 qsub。

基本用法:
  python -m unittest vasp/tests/test_submit_opt_consistency.py -v

参数说明:
  无；测试仅使用临时目录，不访问真实 PBS 队列。
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


OPT_SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts" / "opt"
sys.path.insert(0, str(OPT_SCRIPT_DIR))

import submit_opt  # noqa: E402


class SubmitOptConsistencyTests(unittest.TestCase):
    """覆盖陈旧 POTCAR 与有效输入两条提交路径。"""

    @staticmethod
    def write_poscar(opt_dir: Path, elements: str) -> None:
        opt_dir.joinpath("POSCAR").write_text(
            "\n".join(
                [
                    "test",
                    "1.0",
                    "1 0 0",
                    "0 1 0",
                    "0 0 1",
                    elements,
                    "1 1",
                    "Direct",
                    "0 0 0",
                    "0.5 0.5 0.5",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    @staticmethod
    def write_potcar(opt_dir: Path, *elements: str) -> None:
        sections = [
            f"   TITEL  = PAW_PBE {element}_pv 01Jan2000\n"
            "End of Dataset\n"
            for element in elements
        ]
        opt_dir.joinpath("POTCAR").write_text(
            "".join(sections),
            encoding="utf-8",
        )

    def test_stale_potcar_is_rejected_before_qsub(self) -> None:
        """重写 POSCAR 物种后，旧 POTCAR 不得进入 PBS 队列。"""
        with tempfile.TemporaryDirectory() as tmp:
            opt_dir = Path(tmp)
            (opt_dir / "opt.pbs").write_text("#!/bin/bash\n", encoding="utf-8")
            self.write_poscar(opt_dir, "Fe S")
            self.write_potcar(opt_dir, "Fe", "O")

            with mock.patch.object(submit_opt.subprocess, "run") as run:
                with self.assertRaisesRegex(RuntimeError, "different element orders"):
                    submit_opt.qsub_job(opt_dir, dry_run=False)

            run.assert_not_called()

    def test_matching_inputs_pass_dry_run(self) -> None:
        """元素顺序一致时，dry-run 仍可展示计划提交。"""
        with tempfile.TemporaryDirectory() as tmp:
            opt_dir = Path(tmp)
            (opt_dir / "opt.pbs").write_text("#!/bin/bash\n", encoding="utf-8")
            self.write_poscar(opt_dir, "Fe S")
            self.write_potcar(opt_dir, "Fe", "S")

            self.assertEqual(submit_opt.qsub_job(opt_dir, dry_run=True), "dry-run")


if __name__ == "__main__":
    unittest.main()
