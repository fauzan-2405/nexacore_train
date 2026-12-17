"""RV32I hex disassembler built on top of riscv_decode.py.

Usage examples (from riscv/):
    # Decode 1 or more hex words directly
    python .\\model\\disasm.py 00a12623
    python .\\model\\disasm.py 00100293 0072C463 FE72C8E3 00000073

    # Disassemble an entire .mem file with automatic PC tracking
    python .\\model\\disasm.py -f .\\tb\\imemory_rv32i.mem

    # Disassemble instructions directly from sw/rtl_retire.log using retired PCs
    python .\\model\\disasm.py -r .\\sw\\rtl_retire.log

    # Interactive paste mode (run with no arguments, paste hex lines, press Enter twice)
    python .\\model\\disasm.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from riscv_decode import decode, imm_b, imm_i, imm_j, imm_s, imm_u

ABI_NAMES = (
    "zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2",
    "s0",   "s1", "a0", "a1", "a2", "a3", "a4", "a5",
    "a6",   "a7", "s2", "s3", "s4", "s5", "s6", "s7",
    "s8",   "s9", "s10", "s11", "t3", "t4", "t5", "t6",
)

R_OPS = {
    (0x00, 0x0): "add",
    (0x20, 0x0): "sub",
    (0x00, 0x1): "sll",
    (0x00, 0x2): "slt",
    (0x00, 0x3): "sltu",
    (0x00, 0x4): "xor",
    (0x00, 0x5): "srl",
    (0x20, 0x5): "sra",
    (0x00, 0x6): "or",
    (0x00, 0x7): "and",
}

I_ALU_OPS = {
    0x0: "addi",
    0x2: "slti",
    0x3: "sltiu",
    0x4: "xori",
    0x6: "ori",
    0x7: "andi",
}

LOAD_OPS = {
    0x0: "lb",
    0x1: "lh",
    0x2: "lw",
    0x4: "lbu",
    0x5: "lhu",
}

STORE_OPS = {
    0x0: "sb",
    0x1: "sh",
    0x2: "sw",
}

BRANCH_OPS = {
    0x0: "beq",
    0x1: "bne",
    0x4: "blt",
    0x5: "bge",
    0x6: "bltu",
    0x7: "bgeu",
}


def disassemble_word(word: int, pc: int | None = None) -> tuple[str, str, str]:
    """Return (x_asm, abi_asm, note) for a 32-bit RV32I instruction word."""
    word &= 0xFFFFFFFF
    d = decode(word)
    rx = lambda r: f"x{r}"
    ra = lambda r: ABI_NAMES[r]
    note = ""

    if word == 0x00000000:
        return "unimp", "unimp", "all-zero / empty slot"

    # R-type ALU (0x33)
    if d.opcode == 0x33:
        mnem = R_OPS.get((d.funct7, d.funct3))
        if mnem:
            return (
                f"{mnem} {rx(d.rd)}, {rx(d.rs1)}, {rx(d.rs2)}",
                f"{mnem} {ra(d.rd)}, {ra(d.rs1)}, {ra(d.rs2)}",
                note,
            )

    # I-type ALU (0x13)
    elif d.opcode == 0x13:
        imm = imm_i(word)
        shamt = d.rs2
        if d.funct3 == 0x1 and d.funct7 == 0x00:
            return (
                f"slli {rx(d.rd)}, {rx(d.rs1)}, {shamt}",
                f"slli {ra(d.rd)}, {ra(d.rs1)}, {shamt}",
                note,
            )
        if d.funct3 == 0x5 and d.funct7 in (0x00, 0x20):
            mnem = "srli" if d.funct7 == 0x00 else "srai"
            return (
                f"{mnem} {rx(d.rd)}, {rx(d.rs1)}, {shamt}",
                f"{mnem} {ra(d.rd)}, {ra(d.rs1)}, {shamt}",
                note,
            )
        mnem = I_ALU_OPS.get(d.funct3)
        if mnem:
            if word == 0x00000013:
                note = "pseudo: nop"
            elif mnem == "addi" and d.rs1 == 0:
                note = f"pseudo: li {ra(d.rd)}, {imm} (0x{imm & 0xFFFFFFFF:X})"
            elif mnem == "addi" and imm == 0:
                note = f"pseudo: mv {ra(d.rd)}, {ra(d.rs1)}"
            return (
                f"{mnem} {rx(d.rd)}, {rx(d.rs1)}, {imm}",
                f"{mnem} {ra(d.rd)}, {ra(d.rs1)}, {imm}",
                note,
            )

    # Loads (0x03)
    elif d.opcode == 0x03:
        mnem = LOAD_OPS.get(d.funct3)
        if mnem:
            imm = imm_i(word)
            return (
                f"{mnem} {rx(d.rd)}, {imm}({rx(d.rs1)})",
                f"{mnem} {ra(d.rd)}, {imm}({ra(d.rs1)})",
                note,
            )

    # Stores (0x23)
    elif d.opcode == 0x23:
        mnem = STORE_OPS.get(d.funct3)
        if mnem:
            imm = imm_s(word)
            return (
                f"{mnem} {rx(d.rs2)}, {imm}({rx(d.rs1)})",
                f"{mnem} {ra(d.rs2)}, {imm}({ra(d.rs1)})",
                note,
            )

    # Branches (0x63)
    elif d.opcode == 0x63:
        mnem = BRANCH_OPS.get(d.funct3)
        if mnem:
            off = imm_b(word)
            if pc is not None:
                note = f"target = 0x{(pc + off) & 0xFFFFFFFF:08X}"
            return (
                f"{mnem} {rx(d.rs1)}, {rx(d.rs2)}, {off:+d}",
                f"{mnem} {ra(d.rs1)}, {ra(d.rs2)}, {off:+d}",
                note,
            )

    # JAL (0x6F)
    elif d.opcode == 0x6F:
        off = imm_j(word)
        parts = []
        if d.rd == 0:
            parts.append(f"pseudo: j {off:+d}")
        if pc is not None:
            parts.append(f"target = 0x{(pc + off) & 0xFFFFFFFF:08X}")
        note = "; ".join(parts)
        return (
            f"jal {rx(d.rd)}, {off:+d}",
            f"jal {ra(d.rd)}, {off:+d}",
            note,
        )

    # JALR (0x67)
    elif d.opcode == 0x67 and d.funct3 == 0x0:
        imm = imm_i(word)
        if d.rd == 0 and d.rs1 == 1 and imm == 0:
            note = "pseudo: ret"
        return (
            f"jalr {rx(d.rd)}, {imm}({rx(d.rs1)})",
            f"jalr {ra(d.rd)}, {imm}({ra(d.rs1)})",
            note,
        )

    # LUI (0x37) & AUIPC (0x17)
    elif d.opcode in (0x37, 0x17):
        mnem = "lui" if d.opcode == 0x37 else "auipc"
        u_val = imm_u(word) & 0xFFFFFFFF
        imm20 = (word >> 12) & 0xFFFFF
        if mnem == "lui":
            note = f"upper = 0x{u_val:08X}"
        elif pc is not None:
            note = f"pc + upper = 0x{(pc + u_val) & 0xFFFFFFFF:08X}"
        return (
            f"{mnem} {rx(d.rd)}, 0x{imm20:X}",
            f"{mnem} {ra(d.rd)}, 0x{imm20:X}",
            note,
        )

    # FENCE (0x0F)
    elif d.opcode == 0x0F and d.funct3 == 0x0:
        return "fence", "fence", ""

    # SYSTEM (0x73)
    elif d.opcode == 0x73:
        if word == 0x00000073:
            return "ecall", "ecall", "halt / environment call"
        if word == 0x00100073:
            return "ebreak", "ebreak", "breakpoint"

    return (
        f"unknown (op=0x{d.opcode:02X}, f3={d.funct3}, f7=0x{d.funct7:02X})",
        f"unknown (0x{word:08X})",
        "invalid / unimplemented",
    )


def parse_hex_tokens(lines: list[str], start_pc: int = 0) -> list[tuple[int, int]]:
    """Parse hex tokens from strings/lines into (pc, word) pairs."""
    entries: list[tuple[int, int]] = []
    pc = start_pc
    for raw_line in lines:
        clean = raw_line.split("//")[0].split("#")[0].replace(",", " ").strip()
        if not clean:
            continue
        for tok in clean.split():
            if tok.startswith("@"):
                pc = int(tok[1:], 16) * 4
                continue
            word = int(tok.replace("_", ""), 16) & 0xFFFFFFFF
            entries.append((pc, word))
            pc += 4
    return entries


def parse_retire_log(path: Path) -> list[tuple[int, int]]:
    """Extract (pc, instr) pairs from columns 1 and 2 of rtl_retire.log."""
    entries: list[tuple[int, int]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        if len(tokens) >= 2:
            entries.append((int(tokens[0], 16), int(tokens[1], 16)))
    return entries


def print_table(entries: list[tuple[int, int]], show_pc: bool = True) -> None:
    """Print an aligned disassembly table."""
    if show_pc:
        print(f"{'PC':<10} {'Hex':<10} {'Assembly (xN)':<25} {'Assembly (ABI)':<25} Notes")
        print(f"{'-'*10} {'-'*10} {'-'*25} {'-'*25} {'-'*24}")
    else:
        print(f"{'Hex':<10} {'Assembly (xN)':<25} {'Assembly (ABI)':<25} Notes")
        print(f"{'-'*10} {'-'*25} {'-'*25} {'-'*24}")

    for pc, word in entries:
        x_asm, abi_asm, note = disassemble_word(word, pc if show_pc else None)
        if show_pc:
            print(f"0x{pc:08X} {word:08X}   {x_asm:<25} {abi_asm:<25} {note}")
        else:
            print(f"{word:08X}   {x_asm:<25} {abi_asm:<25} {note}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Decode one or more RV32I hex instruction words into readable assembly."
    )
    parser.add_argument(
        "words",
        nargs="*",
        help="One or more 32-bit hex words (e.g. 00a12623 0x00100293)",
    )
    parser.add_argument(
        "-f",
        "--file",
        type=Path,
        default=None,
        help="Path to a .mem file to disassemble sequentially",
    )
    parser.add_argument(
        "-r",
        "--retire-log",
        type=Path,
        default=None,
        help="Path to rtl_retire.log to disassemble retired (pc, instr) rows",
    )
    parser.add_argument(
        "--start-pc",
        type=lambda s: int(s, 0),
        default=0,
        help="Starting PC byte address (default: 0x0, supports hex like 0x100)",
    )
    parser.add_argument(
        "--no-pc",
        action="store_true",
        help="Hide PC column (useful for isolated single-instruction lookups)",
    )
    args = parser.parse_args()

    if args.retire_log is not None:
        entries = parse_retire_log(args.retire_log)
        show_pc = not args.no_pc
    elif args.file is not None:
        lines = args.file.read_text(encoding="utf-8").splitlines()
        entries = parse_hex_tokens(lines, start_pc=args.start_pc)
        show_pc = not args.no_pc
    elif args.words:
        entries = parse_hex_tokens(args.words, start_pc=args.start_pc)
        show_pc = (len(entries) > 1) and (not args.no_pc)
    else:
        if sys.stdin.isatty():
            print("Paste hex instructions (press Enter on an empty line to decode):")
            pasted: list[str] = []
            while True:
                try:
                    line = input()
                except EOFError:
                    break
                if not line.strip() and pasted:
                    break
                pasted.append(line)
            entries = parse_hex_tokens(pasted, start_pc=args.start_pc)
        else:
            entries = parse_hex_tokens(sys.stdin.read().splitlines(), start_pc=args.start_pc)
        show_pc = (len(entries) > 1) and (not args.no_pc)

    if not entries:
        print("No hex instructions provided.", file=sys.stderr)
        return 1

    print_table(entries, show_pc=show_pc)
    return 0


if __name__ == "__main__":
    sys.exit(main())