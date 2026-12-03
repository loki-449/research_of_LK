#!/usr/bin/env python3
"""
空元素 POTCAR 拼接回归测试。

用途:
  验证空元素序列会在写入前被拒绝，避免截断已有 POTCAR。

基本用法:
  python -m unittest tests/test_vasp_empty_potcar.py

参数说明:
  无命令行参数。
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
VASP_LIB_DIR = REPO_ROOT / "vasp" / "scripts" / "lib"
sys.path.insert(0, str(VASP_LIB_DIR))

from vasp_common import assemble_potcar, cat_potcar_in_order


class EmptyPotcarElementsTest(unittest.TestCase):
    """空元素列表不得创建或覆盖正式 POTCAR。"""

    def test_cat_rejects_empty_elements_before_truncating_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            potcar = target / "POTCAR"
            original = b"existing-valid-potcar\n"
            potcar.write_bytes(original)

            with self.assertRaisesRegex(ValueError, "without any elements"):
                cat_potcar_in_order([], target)

            self.assertEqual(potcar.read_bytes(), original)

    def test_assemble_rejects_empty_elements_before_truncating_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            potcar = target / "POTCAR"
            original = b"existing-valid-potcar\n"
            potcar.write_bytes(original)

            with self.assertRaisesRegex(ValueError, "without any elements"):
                assemble_potcar([], potcar, pbe_lib=target / "unused-library")

            self.assertEqual(potcar.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
