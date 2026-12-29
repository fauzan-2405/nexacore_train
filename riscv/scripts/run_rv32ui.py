"""Batch build, ISS, Vivado xsim, and lockstep regression runner for rv32ui (and custom .mem tests).

Follows the 7-step batch flow from a scratch working directory (default: sim/):
  1. Build   : <prefix>gcc ... -T sw/link.ld <test>.S -o build/<name>.elf
  2. Convert : <prefix>objcopy -O binary -> model/bin2mem.py -> build/<name>.mem
  3. Tohost  : <prefix>nm build/<name>.elf -> parse line ending in " tohost"
  4. ISS     : run Python ISS with tohost=<addr> -> record PASS or FAIL(test N)
  5. RTL     : copy image to prog.mem, run xsim core_sim -runall -testplusarg ...
  6. Compare : run model/compare_retire.py --mem build/<name>.mem --tohost <hex> --rtl-log <trace>
  7. Report  : print summary table (Test, ISS, RTL, Retire, Compare) and exit non-zero on any non-PASS.

Usage (from riscv/):
    python scripts/run_rv32ui.py --iss-only
    python scripts/run_rv32ui.py --vivado-bin "C:/Xilinx/2025.1/Vivado/bin" --tests simple add
    python scripts/run_rv32ui.py --vivado-bin "C:/Xilinx/2025.1/Vivado/bin" --include-custom
    python scripts/run_rv32ui.py --vivado-bin "C:/Xilinx/2025.1/Vivado/bin"
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = REPO_ROOT / "model"
TB_DIR = REPO_ROOT / "tb"
SW_DIR = REPO_ROOT / "sw"
RV32UI_DIR = SW_DIR / "riscv-tests" / "isa" / "rv32ui"
LINK_LD = SW_DIR / "link.ld"

BIN2MEM_PY = MODEL_DIR / "bin2mem.py"
COMPARE_PY = MODEL_DIR / "compare_retire.py"

if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))

from compare_retire import load_hex_mem  # noqa: E402
from iss import ISS  # noqa: E402

ADDR_BITS = 12
MAX_MEM_WORDS = 1 << ADDR_BITS  # 4096 words = 16 KB
SNAPSHOT_NAME = "core_sim"

DEFAULT_SKIPS = {"fence_i", "ma_data"}

CUSTOM_PROGRAMS = [
    "imemory_rv32i",
    "test_loop_asm",
    "x0_and_signed_blt",
    "test_load_store",
    "test_vector_top_rtl",
    "test_alu",
    "test_branch",
    "test_jump",
    "test_csr_ops",
    "test_csr_trap",
    "reset_first_instr",
]


class RowResult(NamedTuple):
    name: str
    tohost_str: str
    iss_result: str
    rtl_result: str
    retire_count: str
    compare_result: str


def resolve_tool(name: str, extra_bin: Path | None = None) -> str:
    """Locate an executable (handling Windows .bat/.exe wrappers) on PATH or extra_bin."""
    if extra_bin is not None:
        hit = shutil.which(name, path=str(extra_bin))
        if hit:
            return hit
    hit = shutil.which(name)
    if hit:
        return hit
    raise FileNotFoundError(
        f"Required tool '{name}' not found on PATH"
        + (f" or in '{extra_bin}'" if extra_bin else "")
        + "."
    )


def discover_rv32ui_tests(only: list[str] | None, extra_skips: set[str]) -> tuple[list[Path], list[str]]:
    """Return (runnable .S paths, skipped names) from sw/riscv-tests/isa/rv32ui."""
    skip_set = DEFAULT_SKIPS | extra_skips
    all_files = sorted(RV32UI_DIR.glob("*.S"))
    if only:
        wanted = set(only)
        selected = [p for p in all_files if p.stem in wanted]
        missing = sorted(wanted - {p.stem for p in selected})
        if missing:
            raise FileNotFoundError(f"Requested rv32ui test(s) not found: {', '.join(missing)}")
        return selected, []

    runnable: list[Path] = []
    skipped: list[str] = []
    for p in all_files:
        if p.stem in skip_set:
            skipped.append(p.stem)
        else:
            runnable.append(p)
    return runnable, skipped


def parse_tohost_from_nm(nm_stdout: str, label: str = "<elf>") -> int:
    """Step 3 helper: Parse `<prefix>nm` output for the line ending in ' tohost'."""
    for raw_line in nm_stdout.splitlines():
        line = raw_line.rstrip()
        if line.endswith(" tohost"):
            tokens = line.split()
            return int(tokens[0], 16)
    raise RuntimeError(f"Symbol 'tohost' not found in nm output for {label}")


def find_tohost(nm_exe: str, elf_path: Path) -> int:
    """Step 3: Run `<prefix>nm` and extract the byte address of `tohost`."""
    proc = subprocess.run(
        [nm_exe, str(elf_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return parse_tohost_from_nm(proc.stdout, str(elf_path))


def build_and_convert(
    src_s: Path,
    build_dir: Path,
    gcc_exe: str,
    objcopy_exe: str,
    nm_exe: str,
) -> tuple[Path, int]:
    """Steps 1-3: Compile .S -> build/<name>.elf -> .bin -> build/<name>.mem, and find tohost."""
    name = src_s.stem
    elf_path = build_dir / f"{name}.elf"
    bin_path = build_dir / f"{name}.bin"
    mem_path = build_dir / f"{name}.mem"

    riscv_tests_root = RV32UI_DIR.parent.parent
    gcc_cmd = [
        gcc_exe,
        "-march=rv32i_zicsr",
        "-mabi=ilp32",
        "-static",
        "-mcmodel=medany",
        "-fvisibility=hidden",
        "-nostdlib",
        "-nostartfiles",
        "-Wl,--no-warn-rwx-segments",
        "-I",
        str(riscv_tests_root / "env" / "p"),
        "-I",
        str(riscv_tests_root / "isa" / "macros" / "scalar"),
        "-T",
        str(LINK_LD),
        str(src_s),
        "-o",
        str(elf_path),
    ]
    subprocess.run(gcc_cmd, check=True, capture_output=True, text=True)
    subprocess.run(
        [objcopy_exe, "-O", "binary", str(elf_path), str(bin_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [sys.executable, str(BIN2MEM_PY), str(bin_path), "-o", str(mem_path)],
        check=True,
        capture_output=True,
        text=True,
    )

    line_count = sum(1 for ln in mem_path.read_text(encoding="utf-8").splitlines() if ln.strip())
    if line_count > MAX_MEM_WORDS:
        raise ValueError(
            f"{mem_path.name} has {line_count} words, exceeding ADDR_BITS={ADDR_BITS} ({MAX_MEM_WORDS} words)"
        )

    tohost_addr = find_tohost(nm_exe, elf_path)
    return mem_path, tohost_addr


def run_iss_model(mem_path: Path, tohost_addr: int | None, max_steps: int) -> tuple[str, int | None]:
    """Step 4: Run ISS with tohost (or next_pc==0 when None) and record PASS or FAIL(test N)."""
    words = load_hex_mem(mem_path, min_words=MAX_MEM_WORDS)
    cpu = ISS(words)
    try:
        log = cpu.run(max_steps=max_steps, tohost=tohost_addr)
    except RuntimeError:
        return "TIMEOUT", None
    except Exception as exc:
        return f"ERR({type(exc).__name__})", None

    if not log:
        return "EMPTY", 0

    if tohost_addr is not None:
        last = log[-1]
        if last.mem_we == 1 and last.mem_addr == (tohost_addr & 0xFFFFFFFF):
            if last.mem_data == 1:
                return "PASS", len(log)
            return f"FAIL(test {last.mem_data >> 1})", len(log)
        return "NO_TOHOST", len(log)

    return ("PASS" if cpu.halted else "NO_HALT"), len(log)


def compile_and_elaborate_rtl(work_dir: Path, xvlog_exe: str, xelab_exe: str) -> None:
    """Compile RTL + testbench once with `xvlog -sv` and elaborate snapshot `core_sim`."""
    src_files = (
        sorted((REPO_ROOT / "rtl" / "common").glob("*.v"))
        + sorted((REPO_ROOT / "rtl" / "single_cycle").glob("*.v"))
        + [TB_DIR / "tb_core_single_cycle.v"]
    )
    src_args = [str(p.resolve()) for p in src_files]

    print(f"[Vivado] xvlog -sv ({len(src_args)} files) in {work_dir} ...")
    subprocess.run([xvlog_exe, "-sv", *src_args], cwd=work_dir, check=True)

    print(
        f"[Vivado] xelab tb_core_single_cycle -s {SNAPSHOT_NAME} "
        "-debug off --relax -timescale 1ns/1ps ..."
    )
    subprocess.run(
        [
            xelab_exe,
            "tb_core_single_cycle",
            "-s",
            SNAPSHOT_NAME,
            "-debug",
            "off",
            "--relax",
            "-timescale",
            "1ns/1ps",
        ],
        cwd=work_dir,
        check=True,
    )


def parse_xsim_result(stdout: str, expect_tohost: bool) -> str:
    """Extract PASS, FAIL(test N), TIMEOUT, or ERROR from captured xsim console output."""
    if "FATAL:" in stdout:
        return "FATAL"
    if "Core did not halt within MAX_CYCLES" in stdout:
        return "TIMEOUT"

    fail_match = re.search(r"FAIL\s*\(test\s*(\d+)\)", stdout)
    if fail_match:
        return f"FAIL(test {fail_match.group(1)})"

    if re.search(r"(?m)^\s*Error:", stdout):
        return "ERROR"

    if expect_tohost:
        if "PASS:" in stdout:
            return "PASS"
        return "UNKNOWN"

    if "Single-cycle core finished" in stdout or "PASS:" in stdout:
        return "PASS"
    return "UNKNOWN"


def build_xsim_command(
    xsim_exe: str,
    trace_rel: str,
    tohost_addr: int | None,
) -> list[str] | str:
    """Build xsim invocation, quoting KEY=VALUE plusargs for Windows .BAT wrappers."""
    plusargs = [f"TRACE={trace_rel}"]
    if tohost_addr is not None:
        plusargs.append(f"TOHOST={tohost_addr:x}")

    if os.name == "nt" and xsim_exe.lower().endswith((".bat", ".cmd")):
        # Windows cmd.exe treats unquoted '=' as an argument delimiter inside .BAT wrappers
        base = subprocess.list2cmdline([xsim_exe, SNAPSHOT_NAME, "-runall"])
        pa_str = " ".join(f'-testplusarg "{pa}"' for pa in plusargs)
        return f"{base} {pa_str}"

    cmd: list[str] = [xsim_exe, SNAPSHOT_NAME, "-runall"]
    for pa in plusargs:
        cmd.extend(["-testplusarg", pa])
    return cmd


def run_rtl_xsim(
    work_dir: Path,
    xsim_exe: str,
    mem_path: Path,
    trace_rel: str,
    tohost_addr: int | None,
) -> tuple[str, int | None]:
    """Step 5: Copy image to prog.mem, run xsim with plusargs, and parse captured output."""
    shutil.copyfile(mem_path, work_dir / "prog.mem")
    trace_path = work_dir / trace_rel
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    if trace_path.exists():
        trace_path.unlink()

    cmd = build_xsim_command(xsim_exe, trace_rel, tohost_addr)
    proc = subprocess.run(cmd, cwd=work_dir, capture_output=True, text=True)
    combined_out = f"{proc.stdout}\n{proc.stderr}"
    if proc.returncode != 0:
        return f"XSIM_ERR({proc.returncode})", None

    rtl_status = parse_xsim_result(combined_out, expect_tohost=(tohost_addr is not None))
    rtl_rows: int | None = None
    if trace_path.is_file():
        rtl_rows = sum(
            1
            for ln in trace_path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        )
    return rtl_status, rtl_rows


def run_compare_cli(
    mem_path: Path,
    trace_path: Path,
    tohost_addr: int | None,
    max_steps: int,
) -> tuple[str, str]:
    """Step 6: Run `compare_retire.py --mem ... [--tohost ...] --rtl-log ...`."""
    if not trace_path.is_file():
        return "NO_LOG", "RTL trace log missing"

    cmd = [
        sys.executable,
        str(COMPARE_PY),
        "--mem",
        str(mem_path),
        "--rtl-log",
        str(trace_path),
        "--imem-addr-bits",
        str(ADDR_BITS),
        "--max-steps",
        str(max_steps),
    ]
    if tohost_addr is not None:
        cmd.extend(["--tohost", f"0x{tohost_addr:x}"])

    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = (proc.stdout or proc.stderr).strip()
    return ("PASS" if proc.returncode == 0 else "FAIL"), out


def print_summary_table(rows: list[RowResult], skipped: list[str]) -> None:
    """Step 7: Print an aligned summary table for all executed tests."""
    headers = ("Test", "TOHOST", "ISS", "RTL", "Retire", "Compare")
    widths = [
        max(len(headers[0]), *(len(r.name) for r in rows), 4),
        max(len(headers[1]), *(len(r.tohost_str) for r in rows), 6),
        max(len(headers[2]), *(len(r.iss_result) for r in rows), 4),
        max(len(headers[3]), *(len(r.rtl_result) for r in rows), 4),
        max(len(headers[4]), *(len(r.retire_count) for r in rows), 6),
        max(len(headers[5]), *(len(r.compare_result) for r in rows), 7),
    ]

    fmt = (
        f"{{:<{widths[0]}}}  {{:>{widths[1]}}}  {{:<{widths[2]}}}  "
        f"{{:<{widths[3]}}}  {{:>{widths[4]}}}  {{:<{widths[5]}}}"
    )
    sep = "  ".join("-" * w for w in widths)

    print("\n" + fmt.format(*headers))
    print(sep)
    for r in rows:
        print(
            fmt.format(
                r.name,
                r.tohost_str,
                r.iss_result,
                r.rtl_result,
                r.retire_count,
                r.compare_result,
            )
        )
    print(sep)
    if skipped:
        print(f"Skipped ({len(skipped)}): {', '.join(skipped)}")


def row_passed(row: RowResult, iss_only: bool) -> bool:
    if iss_only:
        return row.iss_result == "PASS"
    return (
        row.iss_result == "PASS"
        and row.rtl_result == "PASS"
        and row.compare_result == "PASS"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build and run riscv-tests/isa/rv32ui in lockstep across Python ISS and Vivado xsim."
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=REPO_ROOT / "sim",
        help="Scratch simulation folder holding prog.mem, build/, and logs (default: sim/)",
    )
    parser.add_argument(
        "--vivado-bin",
        type=Path,
        default=None,
        help="Optional Vivado bin folder if xvlog/xelab/xsim are not on PATH",
    )
    parser.add_argument(
        "--gcc-prefix",
        default="riscv-none-elf-",
        help="RISC-V GCC prefix (default: riscv-none-elf-)",
    )
    parser.add_argument(
        "--tests",
        nargs="*",
        default=None,
        help="Optional subset of rv32ui test names to run (e.g. --tests simple add lw)",
    )
    parser.add_argument(
        "--skip",
        nargs="*",
        default=[],
        help="Extra rv32ui test names to skip in addition to fence_i and ma_data",
    )
    parser.add_argument(
        "--include-custom",
        action="store_true",
        help="Also run the 11 custom tb/*.mem programs (without TOHOST, stopping on next_pc == 0)",
    )
    parser.add_argument(
        "--no-compile-rtl",
        action="store_true",
        help="Reuse an existing elaborated core_sim snapshot in --work-dir",
    )
    parser.add_argument(
        "--iss-only",
        action="store_true",
        help="Run build + ISS steps only (skip Vivado xvlog/xelab/xsim and compare_retire.py)",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=10000,
        help="Maximum instructions per test in ISS (default: 10000)",
    )
    args = parser.parse_args()

    if not RV32UI_DIR.is_dir():
        print(f"ERROR: rv32ui folder not found: {RV32UI_DIR}", file=sys.stderr)
        return 2
    if not LINK_LD.is_file():
        print(f"ERROR: Linker script not found: {LINK_LD}", file=sys.stderr)
        return 2

    work_dir = args.work_dir.resolve()
    build_dir = work_dir / "build"
    logs_dir = work_dir / "logs"
    build_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    gcc_exe = resolve_tool(f"{args.gcc_prefix}gcc")
    objcopy_exe = resolve_tool(f"{args.gcc_prefix}objcopy")
    nm_exe = resolve_tool(f"{args.gcc_prefix}nm")

    xsim_exe: str | None = None
    if not args.iss_only:
        xsim_exe = resolve_tool("xsim", args.vivado_bin)
        if not args.no_compile_rtl:
            xvlog_exe = resolve_tool("xvlog", args.vivado_bin)
            xelab_exe = resolve_tool("xelab", args.vivado_bin)
            compile_and_elaborate_rtl(work_dir, xvlog_exe, xelab_exe)

    s_files, skipped = discover_rv32ui_tests(args.tests, set(args.skip))
    rows: list[RowResult] = []

    if args.include_custom:
        for name in CUSTOM_PROGRAMS:
            mem_path = TB_DIR / f"{name}.mem"
            if not mem_path.is_file():
                rows.append(RowResult(name, "-", "MISSING", "SKIP", "-", "SKIP"))
                continue

            iss_res, iss_cnt = run_iss_model(mem_path, tohost_addr=None, max_steps=args.max_steps)
            if args.iss_only:
                cnt_str = str(iss_cnt) if iss_cnt is not None else "-"
                rows.append(RowResult(name, "-", iss_res, "SKIP", cnt_str, "SKIP"))
                continue

            assert xsim_exe is not None
            trace_rel = f"logs/custom_{name}.log"
            rtl_res, rtl_cnt = run_rtl_xsim(work_dir, xsim_exe, mem_path, trace_rel, tohost_addr=None)
            cmp_res, cmp_msg = run_compare_cli(
                mem_path, work_dir / trace_rel, tohost_addr=None, max_steps=args.max_steps
            )
            if cmp_res != "PASS":
                print(f"[{name}] compare_retire failure:\n{cmp_msg}")
            cnt_val = rtl_cnt if rtl_cnt is not None else iss_cnt
            rows.append(
                RowResult(name, "-", iss_res, rtl_res, str(cnt_val) if cnt_val is not None else "-", cmp_res)
            )

    for src_s in s_files:
        name = src_s.stem
        try:
            mem_path, tohost_addr = build_and_convert(
                src_s, build_dir, gcc_exe, objcopy_exe, nm_exe
            )
        except Exception as exc:
            print(f"[{name}] Build error: {exc}", file=sys.stderr)
            rows.append(RowResult(name, "-", "BUILD_ERR", "SKIP", "-", "SKIP"))
            continue

        tohost_str = f"0x{tohost_addr:x}"
        iss_res, iss_cnt = run_iss_model(mem_path, tohost_addr=tohost_addr, max_steps=args.max_steps)

        if args.iss_only:
            cnt_str = str(iss_cnt) if iss_cnt is not None else "-"
            rows.append(RowResult(name, tohost_str, iss_res, "SKIP", cnt_str, "SKIP"))
            continue

        assert xsim_exe is not None
        trace_rel = f"logs/{name}.log"
        rtl_res, rtl_cnt = run_rtl_xsim(work_dir, xsim_exe, mem_path, trace_rel, tohost_addr=tohost_addr)
        cmp_res, cmp_msg = run_compare_cli(
            mem_path, work_dir / trace_rel, tohost_addr=tohost_addr, max_steps=args.max_steps
        )
        if cmp_res != "PASS":
            print(f"[{name}] compare_retire failure:\n{cmp_msg}")

        cnt_val = rtl_cnt if rtl_cnt is not None else iss_cnt
        cnt_str = str(cnt_val) if cnt_val is not None else "-"
        rows.append(RowResult(name, tohost_str, iss_res, rtl_res, cnt_str, cmp_res))
        print(
            f"[{name:8s}] tohost={tohost_str:6s} | ISS={iss_res:12s} | "
            f"RTL={rtl_res:12s} | retired={cnt_str:>4s} | compare={cmp_res}"
        )

    print_summary_table(rows, skipped)

    passed_rows = sum(1 for r in rows if row_passed(r, args.iss_only))
    failed_rows = len(rows) - passed_rows
    print(f"Result: {passed_rows}/{len(rows)} passed, {failed_rows} failed.")

    return 0 if (len(rows) > 0 and failed_rows == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())