"""Lockstep retire-log comparator between RTL simulation and the Python ISS.

Runs a Verilog `.mem` program through `ISS`, reads the 8-column hex retire trace
produced by `tb_core_single_cycle.v`, and compares every retired instruction
field by field.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from iss import ISS, RetireEntry

ECALL_INSTR = 0x00000073
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MEM = REPO_ROOT / "tb" / "imemory_rv32i.mem"
DEFAULT_RTL_LOG = REPO_ROOT / "sw" / "rtl_retire.log"

FIELD_NAMES = (
    "pc",
    "instr",
    "rd",
    "rd_value",
    "next_pc",
    "mem_we",
    "mem_addr",
    "mem_data",
)


def load_hex_mem(path: Path, min_words: int = 0) -> list[int]:
    """Load 32-bit hex words from a Verilog .mem file, padding to min_words."""
    words: list[int] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("//")[0].split("#")[0].strip()
        if not line:
            continue
        for token in line.split():
            if token.startswith("@"):
                continue
            words.append(int(token, 16) & 0xFFFFFFFF)

    if len(words) < min_words:
        words.extend([0] * (min_words - len(words)))
    return words


def run_iss_trace(
    mem_path: Path,
    imem_addr_bits: int = 10,
    start_pc: int = 0,
    max_steps: int = 2000,
) -> list[RetireEntry]:
    """Step the ISS using the exact halt criteria of tb_core_single_cycle.v."""
    words = load_hex_mem(mem_path, min_words=(1 << imem_addr_bits))
    cpu = ISS(words, start_pc=start_pc)
    log: list[RetireEntry] = []

    for _ in range(max_steps):
        entry = cpu.step()
        log.append(entry)
        if cpu.halted or (entry.instr == ECALL_INSTR) or (entry.next_pc == 0):
            break
    else:
        raise RuntimeError(
            f"ISS did not halt within max_steps={max_steps} "
            f"(last PC=0x{cpu.pc:08x})"
        )

    return log


def format_entry(entry: RetireEntry) -> str:
    """Format a RetireEntry identically to tb_core_single_cycle.v's $fdisplay."""
    return (
        f"{entry.pc:08x} {entry.instr:08x} {entry.rd:02x} {entry.rd_value:08x} "
        f"{entry.next_pc:08x} {entry.mem_we:01x} {entry.mem_addr:08x} {entry.mem_data:08x}"
    )


def parse_rtl_line(raw_line: str) -> RetireEntry | None:
    """Parse one 8-column hex line from rtl_retire.log; returns None on X/Z or bad format."""
    tokens = raw_line.strip().split()
    if len(tokens) != 8:
        return None
    try:
        vals = [int(tok, 16) for tok in tokens]
    except ValueError:
        return None
    return RetireEntry(*vals)


def compare_logs(
    rtl_raw_lines: list[str],
    iss_log: list[RetireEntry],
) -> tuple[bool, list[str]]:
    """Compare RTL log lines against ISS RetireEntry list field by field."""
    messages: list[str] = []
    total = max(len(rtl_raw_lines), len(iss_log))

    for idx in range(total):
        line_no = idx + 1

        if idx >= len(rtl_raw_lines):
            messages.append(f"Mismatch at line {line_no} (RTL log ended early):")
            messages.append("  RTL: <EOF>")
            messages.append(f"  ISS: {format_entry(iss_log[idx])}")
            return False, messages

        if idx >= len(iss_log):
            messages.append(f"Mismatch at line {line_no} (ISS halted earlier than RTL):")
            messages.append(f"  RTL: {format_entry(parse_rtl_line(rtl_raw_lines[idx])) if parse_rtl_line(rtl_raw_lines[idx]) else rtl_raw_lines[idx].strip()}")
            messages.append("  ISS: <EOF>")
            return False, messages

        rtl_raw = rtl_raw_lines[idx].strip()
        rtl_entry = parse_rtl_line(rtl_raw)
        iss_entry = iss_log[idx]
        iss_str = format_entry(iss_entry)

        if rtl_entry is None:
            messages.append(
                f"Mismatch at line {line_no} (malformed line or X/Z value in RTL log):"
            )
            messages.append(f"  RTL: {rtl_raw}")
            messages.append(f"  ISS: {iss_str}")
            return False, messages

        is_ecall_row = (rtl_entry.instr == ECALL_INSTR) and (iss_entry.instr == ECALL_INSTR)
        bad_fields: list[str] = []

        for field in FIELD_NAMES:
            rtl_val = getattr(rtl_entry, field)
            iss_val = getattr(iss_entry, field)
            if rtl_val != iss_val:
                if is_ecall_row and field == "next_pc":
                    messages.append(
                        f"NOTE: Line {line_no} (ecall): RTL and ISS disagree on next_pc "
                        f"(RTL=0x{rtl_val:08x}, ISS=0x{iss_val:08x}) -- ignored."
                    )
                else:
                    bad_fields.append(field)

        if is_ecall_row and (rtl_entry.next_pc == iss_entry.next_pc):
            messages.append(
                f"NOTE: Line {line_no} (ecall): RTL and ISS agree on next_pc "
                f"(0x{rtl_entry.next_pc:08x})."
            )

        if bad_fields:
            fields_joined = ", ".join(bad_fields)
            messages.append(f"Mismatch at line {line_no} (fields: {fields_joined}):")
            messages.append(f"  RTL: {format_entry(rtl_entry)}")
            messages.append(f"  ISS: {iss_str}")
            return False, messages

    messages.append(
        f"PASS: All {total} retired instructions match field by field "
        f"(columns: {' '.join(FIELD_NAMES)})."
    )
    return True, messages


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare RTL retire trace against Python ISS field by field."
    )
    parser.add_argument(
        "--mem",
        type=Path,
        default=DEFAULT_MEM,
        help="Path to program .mem file (default: tb/imemory_rv32i.mem)",
    )
    parser.add_argument(
        "--rtl-log",
        type=Path,
        default=DEFAULT_RTL_LOG,
        help="Path to RTL retire log file (default: sw/rtl_retire.log)",
    )
    parser.add_argument(
        "--imem-addr-bits",
        type=int,
        default=10,
        help="IMEM ADDR_BITS parameter matching core_single_cycle (default: 10)",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=2000,
        help="Maximum instructions to step in ISS (default: 2000)",
    )
    args = parser.parse_args()

    if not args.mem.is_file():
        print(f"ERROR: Program file not found: {args.mem}", file=sys.stderr)
        return 2
    if not args.rtl_log.is_file():
        print(f"ERROR: RTL log file not found: {args.rtl_log}", file=sys.stderr)
        return 2

    rtl_lines = [
        line
        for line in args.rtl_log.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    iss_log = run_iss_trace(
        mem_path=args.mem,
        imem_addr_bits=args.imem_addr_bits,
        max_steps=args.max_steps,
    )

    passed, messages = compare_logs(rtl_lines, iss_log)
    for msg in messages:
        print(msg)

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())