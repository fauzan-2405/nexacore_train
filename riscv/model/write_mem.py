"""Write encoded RV32I instruction lists to Verilog $readmemh (.mem) files.

Usage examples (from riscv/):
    # Write tb/test_loop_asm.mem
    python .\\model\\write_mem.py --program test_loop_asm

    # Overwrite tb/imemory_rv32i.mem directly so Vivado runs it without changing INIT_FILE
    python .\\model\\write_mem.py --program test_loop_asm -o .\\tb\\imemory_rv32i.mem

    # List all registered programs
    python .\\model\\write_mem.py --list
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from riscv_encode import b_type, i_type, j_type, r_type, s_type, u_type

MASK32 = 0xFFFFFFFF
REPO_ROOT = Path(__file__).resolve().parent.parent
TB_DIR = REPO_ROOT / "tb"


def write_mem(words: Sequence[int], output_path: Path | str) -> Path:
    """Write a sequence of 32-bit instruction words to a Verilog .mem file."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{w & MASK32:08X}" for w in words]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------
# Registered Programs (shared between pytest ISS tests and RTL .mem files)
# ------------------------------------------------------------------
TEST_LOOP_ASM: list[int] = [
    i_type(1, 0, 0x0, 5),         # 0x00: addi x5, x0, 1
    i_type(0, 0, 0x0, 6),         # 0x04: addi x6, x0, 0
    i_type(11, 0, 0x0, 7),        # 0x08: addi x7, x0, 11
    b_type(16, 7, 5, 0x5),        # 0x0C: bge  x5, x7, exit (+16 -> 0x1C)
    r_type(0x00, 5, 6, 0x0, 6),   # 0x10: add  x6, x6, x5
    i_type(1, 5, 0x0, 5),         # 0x14: addi x5, x5, 1
    j_type(-12, 0),               # 0x18: jal  x0, loop (-12 -> 0x0C)
    i_type(10, 0, 0x0, 10),       # 0x1C: addi a0, x0, 10
    0x00000073,                   # 0x20: ecall
]

TEST_X0_AND_SIGNED_BLT: list[int] = [
    i_type(99, 0, 0x0, 0),        # 0x00: addi x0, x0, 99
    i_type(-1, 0, 0x0, 5),        # 0x04: addi x5, x0, -1
    i_type(1, 0, 0x0, 6),         # 0x08: addi x6, x0, 1
    b_type(8, 6, 5, 0x4),         # 0x0C: blt  x5, x6, +8
    i_type(1, 0, 0x0, 7),         # 0x10: addi x7, x0, 1
    0x00000073,                   # 0x14: ecall
]

# Add any future test programs here to make them available via `--program <name>`
PROGRAMS: dict[str, list[int]] = {
    "test_loop_asm": TEST_LOOP_ASM,
    "x0_and_signed_blt": TEST_X0_AND_SIGNED_BLT,
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a Verilog .mem file from riscv_encode word lists."
    )
    parser.add_argument(
        "-p",
        "--program",
        choices=sorted(PROGRAMS.keys()),
        default="test_loop_asm",
        help="Registered program name to export (default: test_loop_asm)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output .mem path (default: tb/<program>.mem)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all registered programs and exit",
    )
    args = parser.parse_args()

    if args.list:
        for name, words in PROGRAMS.items():
            print(f"{name:22s} ({len(words)} words)")
        return

    words = PROGRAMS[args.program]
    out_path = args.output if args.output is not None else (TB_DIR / f"{args.program}.mem")
    written = write_mem(words, out_path)

    print(f"Wrote {len(words)} words for '{args.program}' to {written}:")
    for idx, w in enumerate(words):
        print(f"  0x{idx * 4:02X}: {w & MASK32:08X}")


if __name__ == "__main__":
    main()