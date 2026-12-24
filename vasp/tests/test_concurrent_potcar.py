#!/usr/bin/env python3
"""
test_concurrent_potcar.py — POTCAR 并发组装回归测试。

用途:
  验证两个进程语义等价的并发组装不会混用各自赝势库中的单元素文件。

基本用法:
  python3 -m unittest vasp/tests/test_concurrent_potcar.py -v

参数说明:
  无命令行参数；测试仅使用 Python 标准库和临时目录。
"""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock


LIB_DIR = Path(__file__).resolve().parents[1] / "scripts" / "lib"
sys.path.insert(0, str(LIB_DIR))

import vasp_common  # noqa: E402


class ConcurrentPotcarTests(unittest.TestCase):
    """验证并发调用只能发布一份完整、一致的 POTCAR。"""

    def test_default_assembly_removes_stale_single_files(self) -> None:
        """默认模式保持原有语义，不在目标目录遗留单元素文件。"""
        contents = {
            "H": b"PAW_PBE H 01Jan2020\nZVAL = 1.0\nhydrogen\n",
            "O": b"PAW_PBE O 01Jan2020\nZVAL = 6.0\noxygen\n",
        }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for element, data in contents.items():
                source = root / "pbe" / element / "POTCAR"
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_bytes(data)

            output = root / "work" / "POTCAR"
            output.parent.mkdir()
            for element in contents:
                (output.parent / f"{element}.POTCAR").write_bytes(b"stale\n")

            vasp_common.assemble_potcar(
                ["H", "O"],
                output,
                pbe_lib=root / "pbe",
            )

            self.assertEqual(output.read_bytes(), contents["H"] + contents["O"])
            self.assertFalse((output.parent / "H.POTCAR").exists())
            self.assertFalse((output.parent / "O.POTCAR").exists())

    def test_concurrent_assemblies_do_not_mix_sources(self) -> None:
        """交错复制不同赝势库时，正式文件必须完整来自其中一套库。"""
        contents = {
            ("a", "H"): b"PAW_PBE H 01Jan2020\nZVAL = 1.0\nsource-a-h\n",
            ("a", "O"): b"PAW_PBE O 01Jan2020\nZVAL = 6.0\nsource-a-o\n",
            ("b", "H"): b"PAW_PBE H 01Jan2020\nZVAL = 1.0\nsource-b-h\n",
            ("b", "O"): b"PAW_PBE O 01Jan2020\nZVAL = 6.0\nsource-b-o\n",
        }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for (library, element), data in contents.items():
                source = root / f"pbe-{library}" / element / "POTCAR"
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_bytes(data)

            output = root / "work" / "POTCAR"
            a_h_written = threading.Event()
            b_copy_done = threading.Event()
            a_copy_done = threading.Event()
            failures = []
            real_write_bytes = Path.write_bytes
            real_cat = vasp_common.cat_potcar_in_order

            def coordinated_write(path: Path, data: bytes) -> int:
                thread_name = threading.current_thread().name
                if thread_name == "writer-b" and data == contents[("b", "H")]:
                    self.assertTrue(a_h_written.wait(timeout=5))

                result = real_write_bytes(path, data)

                if thread_name == "writer-a" and data == contents[("a", "H")]:
                    a_h_written.set()
                    self.assertTrue(b_copy_done.wait(timeout=5))
                elif thread_name == "writer-b" and data == contents[("b", "O")]:
                    b_copy_done.set()
                elif thread_name == "writer-a" and data == contents[("a", "O")]:
                    a_copy_done.set()
                return result

            def coordinated_cat(*args, **kwargs):
                if threading.current_thread().name == "writer-b":
                    self.assertTrue(a_copy_done.wait(timeout=5))
                return real_cat(*args, **kwargs)

            def assemble(library: str) -> None:
                try:
                    vasp_common.assemble_potcar(
                        ["H", "O"],
                        output,
                        pbe_lib=root / f"pbe-{library}",
                        keep_single_files=True,
                    )
                except BaseException as exc:  # pragma: no cover - 传回主线程断言
                    failures.append(exc)

            with mock.patch.object(Path, "write_bytes", coordinated_write), mock.patch.object(
                vasp_common,
                "cat_potcar_in_order",
                coordinated_cat,
            ):
                threads = [
                    threading.Thread(target=assemble, args=("a",), name="writer-a"),
                    threading.Thread(target=assemble, args=("b",), name="writer-b"),
                ]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=10)

            self.assertTrue(all(not thread.is_alive() for thread in threads))
            self.assertEqual(failures, [])
            self.assertIn(
                output.read_bytes(),
                (
                    contents[("a", "H")] + contents[("a", "O")],
                    contents[("b", "H")] + contents[("b", "O")],
                ),
            )


if __name__ == "__main__":
    unittest.main()
