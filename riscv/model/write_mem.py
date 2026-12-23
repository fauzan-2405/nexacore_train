"""Write encoded RV32I instruction lists to Verilog $readmemh (.mem) files.

Usage examples (from riscv/):
    # Overwrite tb/imemory_rv32i.mem directly so Vivado runs it without changing INIT_FILE
    python .\\model\\write_mem.py --program test_alu_cases -o .\\tb\\imemory_rv32i.mem
    python .\\model\\write_mem.py --program test_branch_cases -o .\\tb\\imemory_rv32i.mem

    # Or write dedicated tb/<program>.mem files
    python .\\model\\write_mem.py --program test_alu_cases

    # List all registered programs
    python .\\model\\write_mem.py --list
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from cases import ALU_CASES, BRANCH_CASES
from iss import CSR_MCAUSE, CSR_MEPC, CSR_MTVEC, ECALL_INSTR, MRET_INSTR
from riscv_decode import sign_extend
from riscv_encode import b_type, csr_insn, i_type, j_type, r_type, s_type, u_type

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


def li32(rd: int, val: int) -> list[int]:
    """Expand a 32-bit constant load into [addi], [lui], or [lui, addi]."""
    uval = val & MASK32
    sval = sign_extend(uval, 32)
    if -2048 <= sval <= 2047:
        return [i_type(sval, rs1=0, funct3=0x0, rd=rd)]

    lo12 = sign_extend(uval & 0xFFF, 12)
    hi20 = ((uval - lo12) >> 12) & 0xFFFFF
    if lo12 == 0:
        return [u_type(hi20, rd=rd, opcode=0x37)]
    return [
        u_type(hi20, rd=rd, opcode=0x37),
        i_type(lo12, rs1=rd, funct3=0x0, rd=rd),
    ]


def build_alu_program() -> tuple[list[int], list[int]]:
    """Build test_alu program and record the word index of each ALU_CASES instruction."""
    prog: list[int] = []
    case_indices: list[int] = []

    for _name, word, a, b, _expected in ALU_CASES:
        prog.extend(li32(1, a))
        prog.extend(li32(2, b))
        case_indices.append(len(prog))  # Straight-line: word index == retire log index
        prog.append(word)

    prog.append(0x00000073)  # ecall
    return prog, case_indices


TEST_ALU, TEST_ALU_INDICES = build_alu_program()


def build_branch_program() -> tuple[list[int], list[int]]:
    """Build test_branch program and record the byte PC of each branch instruction."""
    prog: list[int] = []
    branch_pcs: list[int] = []

    for case_num, (_name, funct3, a, b, _taken) in enumerate(BRANCH_CASES, start=1):
        prog.extend(li32(1, a))
        prog.extend(li32(2, b))
        branch_pcs.append(4 * len(prog))
        prog.append(b_type(8, 2, 1, funct3))          # taken: skips +8
        prog.append(i_type(case_num, 0, 0x0, 3))      # addi x3, x0, case_num (runs if NOT taken)

    prog.append(0x00000073)  # ecall (a taken last branch lands right here)
    return prog, branch_pcs


TEST_BRANCH, TEST_BRANCH_PCS = build_branch_program()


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

TEST_LOAD_STORE: list[int] = [
    # --- Part A: SW 0xDEADBEEF at 0x100 (-4(x1)) + 9 little-endian sub-word loads ---
    *li32(1, 0x104),                                    # 0x00: addi x1, x0, 0x104
    *li32(2, 0xDEADBEEF),                               # 0x04..0x08: lui + addi -> x2 = 0xDEADBEEF
    s_type(-4, rs2=2, rs1=1, funct3=0x2),               # 0x0C: sw  x2, -4(x1) -> [0x100]=0xDEADBEEF
    i_type(-4, rs1=1, funct3=0x2, rd=3,  opcode=0x03),  # 0x10: lw  x3, -4(x1) -> 0xDEADBEEF
    i_type(-4, rs1=1, funct3=0x0, rd=4,  opcode=0x03),  # 0x14: lb  x4, -4(x1) -> 0xFFFFFFEF
    i_type(-4, rs1=1, funct3=0x4, rd=5,  opcode=0x03),  # 0x18: lbu x5, -4(x1) -> 0x000000EF
    i_type(-3, rs1=1, funct3=0x0, rd=6,  opcode=0x03),  # 0x1C: lb  x6, -3(x1) -> 0xFFFFFFBE
    i_type(-3, rs1=1, funct3=0x4, rd=7,  opcode=0x03),  # 0x20: lbu x7, -3(x1) -> 0x000000BE
    i_type(-4, rs1=1, funct3=0x1, rd=8,  opcode=0x03),  # 0x24: lh  x8, -4(x1) -> 0xFFFFBEEF
    i_type(-4, rs1=1, funct3=0x5, rd=9,  opcode=0x03),  # 0x28: lhu x9, -4(x1) -> 0x0000BEEF
    i_type(-2, rs1=1, funct3=0x1, rd=11, opcode=0x03),  # 0x2C: lh  x11,-2(x1) -> 0xFFFFDEAD
    i_type(-2, rs1=1, funct3=0x5, rd=12, opcode=0x03),  # 0x30: lhu x12,-2(x1) -> 0x0000DEAD

    # --- Part B: Partial SH/SB lane overwrites at 0x200 + positive sign-ext + lw x0 ---
    *li32(1,  0x200),                                   # 0x34: addi x1, x0, 0x200
    *li32(2,  0xFFFFFFFF),                              # 0x38: addi x2, x0, -1
    *li32(13, 0xABCD1234),                              # 0x3C..0x40: lui + addi -> x13 = 0xABCD1234
    *li32(14, 0x9988777A),                              # 0x44..0x48: lui + addi -> x14 = 0x9988777A
    s_type(0, rs2=2,  rs1=1, funct3=0x2),               # 0x4C: sw x2,  0(x1) -> [0x200..203]=0xFFFFFFFF
    s_type(2, rs2=13, rs1=1, funct3=0x1),               # 0x50: sh x13, 2(x1) -> [0x202..203]=0x1234
    s_type(1, rs2=14, rs1=1, funct3=0x0),               # 0x54: sb x14, 1(x1) -> [0x201]    =0x7A
    i_type(0, rs1=1, funct3=0x2, rd=15, opcode=0x03),   # 0x58: lw x15, 0(x1) -> 0x12347AFF
    i_type(1, rs1=1, funct3=0x0, rd=16, opcode=0x03),   # 0x5C: lb x16, 1(x1) -> 0x0000007A (positive)
    i_type(2, rs1=1, funct3=0x1, rd=17, opcode=0x03),   # 0x60: lh x17, 2(x1) -> 0x00001234 (positive)
    i_type(8, rs1=1, funct3=0x2, rd=18, opcode=0x03),   # 0x64: lw x18, 8(x1) -> 0x00000000 (unwritten)
    i_type(0, rs1=1, funct3=0x2, rd=0,  opcode=0x03),   # 0x68: lw x0,  0(x1) -> x0 stays 0

    # --- Part C: 12-row sign/zero-extension table on 0x80FF7F01 at 0x000 ---
    *li32(2, 0x80FF7F01),                               # 0x6C..0x70: lui + addi -> x2 = 0x80FF7F01
    s_type(0, rs2=2, rs1=0, funct3=0x2),                # 0x74: sw  x2, 0(x0) -> [0x000]=0x80FF7F01
    i_type(0, rs1=0, funct3=0x0, rd=19, opcode=0x03),   # 0x78: lb  x19, 0(x0) -> 0x00000001
    i_type(1, rs1=0, funct3=0x0, rd=20, opcode=0x03),   # 0x7C: lb  x20, 1(x0) -> 0x0000007F
    i_type(2, rs1=0, funct3=0x0, rd=21, opcode=0x03),   # 0x80: lb  x21, 2(x0) -> 0xFFFFFFFF
    i_type(3, rs1=0, funct3=0x0, rd=22, opcode=0x03),   # 0x84: lb  x22, 3(x0) -> 0xFFFFFF80
    i_type(0, rs1=0, funct3=0x4, rd=23, opcode=0x03),   # 0x88: lbu x23, 0(x0) -> 0x00000001
    i_type(1, rs1=0, funct3=0x4, rd=24, opcode=0x03),   # 0x8C: lbu x24, 1(x0) -> 0x0000007F
    i_type(2, rs1=0, funct3=0x4, rd=25, opcode=0x03),   # 0x90: lbu x25, 2(x0) -> 0x000000FF
    i_type(3, rs1=0, funct3=0x4, rd=26, opcode=0x03),   # 0x94: lbu x26, 3(x0) -> 0x00000080
    i_type(0, rs1=0, funct3=0x1, rd=27, opcode=0x03),   # 0x98: lh  x27, 0(x0) -> 0x00007F01
    i_type(2, rs1=0, funct3=0x1, rd=28, opcode=0x03),   # 0x9C: lh  x28, 2(x0) -> 0xFFFF80FF
    i_type(0, rs1=0, funct3=0x5, rd=29, opcode=0x03),   # 0xA0: lhu x29, 0(x0) -> 0x00007F01
    i_type(2, rs1=0, funct3=0x5, rd=30, opcode=0x03),   # 0xA4: lhu x30, 2(x0) -> 0x000080FF

    0x00000073,                                         # 0xA8: ecall
]

TEST_JUMP: list[int] = [
    i_type(0,  rs1=0, funct3=0x0, rd=0),                   # 0x00: addi  x0, x0, 0 (nop)
    u_type(0xFFFFF, rd=3, opcode=0x17),                    # 0x04: auipc x3, 0xFFFFF
    u_type(0x1,     rd=4, opcode=0x17),                    # 0x08: auipc x4, 0x1
    u_type(0x80000, rd=5, opcode=0x37),                    # 0x0C: lui   x5, 0x80000
    u_type(0x0,     rd=6, opcode=0x17),                    # 0x10: auipc x6, 0x0
    i_type(12, rs1=6, funct3=0x0, rd=7,  opcode=0x67),     # 0x14: jalr  x7, x6, 12   -> 0x1C
    i_type(99, rs1=0, funct3=0x0, rd=20),                  # 0x18: addi  x20, x0, 99  (skipped)
    i_type(25, rs1=6, funct3=0x0, rd=8),                   # 0x1C: addi  x8, x6, 25   -> 0x29 (odd)
    i_type(0,  rs1=8, funct3=0x0, rd=0,  opcode=0x67),     # 0x20: jalr  x0, x8, 0    -> 0x28 (& ~1)
    i_type(98, rs1=0, funct3=0x0, rd=20),                  # 0x24: addi  x20, x0, 98  (skipped)
    u_type(0x0,     rd=9, opcode=0x17),                    # 0x28: auipc x9, 0x0      -> 0x28
    i_type(16, rs1=9, funct3=0x0, rd=9),                   # 0x2C: addi  x9, x9, 16   -> 0x38
    i_type(0,  rs1=9, funct3=0x0, rd=9,  opcode=0x67),     # 0x30: jalr  x9, x9, 0    -> 0x38, x9=0x34
    i_type(97, rs1=0, funct3=0x0, rd=20),                  # 0x34: addi  x20, x0, 97  (skipped)
    j_type(8,  rd=10),                                     # 0x38: jal   x10, 8       -> 0x40
    i_type(96, rs1=0, funct3=0x0, rd=20),                  # 0x3C: addi  x20, x0, 96  (skipped)
    0x00000073,                                            # 0x40: ecall
]

TEST_CSR_TRAP: list[int] = [
    i_type(0x20, 0, 0x0, 1),               # 0x00: addi   x1, x0, 0x20 (trap handler base)
    csr_insn(CSR_MTVEC, 1, 0x1, 0),        # 0x04: csrrw  x0, mtvec, x1
    i_type(42, 0, 0x0, 10),                # 0x08: addi   x10, x0, 42
    ECALL_INSTR,                           # 0x0C: ecall  -> mepc=0x0C, mcause=11, next_pc=0x20
    i_type(8, 10, 0x0, 11),                # 0x10: addi   x11, x10, 8  (resumed: 142 + 8 = 150)
    csr_insn(CSR_MTVEC, 0, 0x5, 0),        # 0x14: csrrwi x0, mtvec, 0 (clear mtvec to halt)
    ECALL_INSTR,                           # 0x18: ecall  -> mepc=0x18, mcause=11, next_pc=0x00 (halts)
    i_type(99, 0, 0x0, 20),                # 0x1C: addi   x20, x0, 99  (never executed)
    # --- Trap handler at mtvec = 0x20 ---
    csr_insn(CSR_MCAUSE, 0, 0x2, 12),      # 0x20: csrrs  x12, mcause, x0 -> 11
    csr_insn(CSR_MEPC,   0, 0x2, 13),      # 0x24: csrrs  x13, mepc, x0   -> 0x0C
    i_type(4, 13, 0x0, 14),                # 0x28: addi   x14, x13, 4     -> 0x10
    csr_insn(CSR_MEPC,  14, 0x1, 0),       # 0x2C: csrrw  x0, mepc, x14   -> mepc=0x10
    i_type(100, 10, 0x0, 10),              # 0x30: addi   x10, x10, 100   -> 142
    MRET_INSTR,                            # 0x34: mret   -> next_pc = mepc = 0x10
]

# TEST_ALU_CASES: list[int] = build_alu_cases_program()
# TEST_BRANCH_CASES: list[int] = build_branch_cases_program()

PROGRAMS: dict[str, list[int]] = {
    "test_loop_asm": TEST_LOOP_ASM,
    "x0_and_signed_blt": TEST_X0_AND_SIGNED_BLT,
    "test_load_store": TEST_LOAD_STORE,
    "test_alu": TEST_ALU,
    "test_branch": TEST_BRANCH,
    "test_jump": TEST_JUMP,
    "test_csr_trap": TEST_CSR_TRAP,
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