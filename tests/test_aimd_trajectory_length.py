#!/usr/bin/env python3
"""
AIMD 轨迹长度校验回归测试。

用途:
  验证单帧 XDATCAR 会被拒绝，避免发布全零 MSD/RMSD；两帧轨迹仍可读取。

基本用法:
  python -m unittest tests/test_aimd_trajectory_length.py

参数说明:
  无命令行参数。
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[1]
AIMD_LIB_DIR = REPO_ROOT / "AIMD" / "scripts" / "lib"
AIMD_SCRIPT_DIR = REPO_ROOT / "AIMD" / "scripts" / "MSD_RMSD"
sys.path.insert(0, str(AIMD_SCRIPT_DIR))
sys.path.insert(0, str(AIMD_LIB_DIR))

from extract_msd_flex import extract_one, main as extract_main
from msd_common import InsufficientTrajectoryFramesError, load_dat, read_xdatcar
from run_msd_batch import main as batch_main
from xdatcar_msd_flex import main as xdatcar_main


class TrajectoryLengthTest(unittest.TestCase):
    """检查 MSD 输入至少包含一次真实时间演化。"""

    @staticmethod
    def _write_xdatcar(path: Path, frame_count: int) -> None:
        header = """test
1.0
1.0 0.0 0.0
0.0 1.0 0.0
0.0 0.0 1.0
H
1
"""
        frames = "".join(
            f"Direct configuration= {index + 1}\n{0.1 * index:.8f} 0.0 0.0\n"
            for index in range(frame_count)
        )
        path.write_text(header + frames, encoding="utf-8")

    def _write_system(self, work_root: Path, name: str, frame_count: int) -> Path:
        aimd_dir = work_root / name / "AIMD"
        aimd_dir.mkdir(parents=True)
        xdatcar = aimd_dir / "XDATCAR"
        self._write_xdatcar(xdatcar, frame_count=frame_count)
        (aimd_dir / "INCAR").write_text("POTIM = 1.0\n", encoding="utf-8")
        return xdatcar

    def test_single_frame_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xdatcar = Path(tmp) / "XDATCAR"
            self._write_xdatcar(xdatcar, frame_count=1)

            with self.assertRaisesRegex(
                InsufficientTrajectoryFramesError,
                "At least 2 trajectory frames",
            ):
                read_xdatcar(xdatcar)

    def test_single_frame_is_not_published(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_root = Path(tmp)
            xdatcar = self._write_system(work_root, "single", frame_count=1)

            ok = extract_one(
                xdatcar=xdatcar,
                work_root=work_root,
                dt=None,
                output=None,
                stride=1,
                elements=None,
                element_order="file",
                keep_local=False,
                no_publish=False,
                dry_run=False,
            )

            self.assertFalse(ok)
            self.assertFalse((work_root / "single" / "msd_data.dat").exists())
            self.assertFalse(
                (work_root / "MSD_data_for_origin" / "single_msd_data.dat").exists()
            )

    def test_single_frame_cli_entries_return_failure_without_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_root = Path(tmp)
            xdatcar = self._write_system(work_root, "single", frame_count=1)

            with patch("builtins.print"):
                extract_status = extract_main(
                    [str(xdatcar), "--work-root", str(work_root)]
                )
                combined_status = xdatcar_main(
                    [
                        str(xdatcar),
                        "--work-root",
                        str(work_root),
                        "--write-dat",
                        "--no-plot",
                    ]
                )

            self.assertEqual(extract_status, 1)
            self.assertEqual(combined_status, 1)
            self.assertFalse((work_root / "single" / "msd_data.dat").exists())
            self.assertFalse(
                (work_root / "MSD_data_for_origin" / "single_msd_data.dat").exists()
            )

    def test_batch_continues_after_single_frame_system(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_root = Path(tmp)
            self._write_system(work_root, "a-single", frame_count=1)
            self._write_system(work_root, "b-valid", frame_count=2)

            with patch("builtins.print"):
                batch_main(["--work-root", str(work_root), "--stride", "1"])

            self.assertFalse(
                (
                    work_root
                    / "MSD_data_for_origin"
                    / "a-single_msd_data.dat"
                ).exists()
            )
            valid_output = (
                work_root / "MSD_data_for_origin" / "b-valid_msd_data.dat"
            )
            self.assertTrue(valid_output.is_file())
            data = load_dat(valid_output)
            self.assertAlmostEqual(data["H_MSD(A2)"][-1], 0.01)

    def test_two_frames_are_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xdatcar = Path(tmp) / "XDATCAR"
            self._write_xdatcar(xdatcar, frame_count=2)

            positions, elements = read_xdatcar(xdatcar)

            self.assertEqual(positions.shape, (2, 1, 3))
            self.assertEqual(elements, ["H"])


if __name__ == "__main__":
    unittest.main()
