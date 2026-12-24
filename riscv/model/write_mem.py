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
from iss import (
    CSR_MCAUSE,
    CSR_MEPC,
    CSR_MHARTID,
    CSR_MISA,
    CSR_MSCRATCH,
    CSR_MSTATUS,
    CSR_MTVEC,
    CSR_SATP,
    ECALL_INSTR,
    MRET_INSTR,
)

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

TEST_CSR_OPS: list[int] = [
    # --- Part A: CSRRW round-trip on mscratch (rd == rs1 swap & rs1 == x0 write-zero) ---
    *li32(1, 0xCAFEBABE),                       # 0x00..0x04: x1 = 0xCAFEBABE
    *li32(2, 0x12345678),                       # 0x08..0x0C: x2 = 0x12345678
    *li32(5, 0xA5A500FF),                       # 0x10..0x14: x5 = 0xA5A500FF
    csr_insn(CSR_MSCRATCH, 1, 0x1, 3),          # 0x18: csrrw  x3, mscratch, x1 -> x3=0x00000000, csr=0xCAFEBABE
    csr_insn(CSR_MSCRATCH, 2, 0x1, 4),          # 0x1C: csrrw  x4, mscratch, x2 -> x4=0xCAFEBABE, csr=0x12345678
    csr_insn(CSR_MSCRATCH, 5, 0x1, 5),          # 0x20: csrrw  x5, mscratch, x5 -> x5=0x12345678, csr=0xA5A500FF
    csr_insn(CSR_MSCRATCH, 0, 0x1, 6),          # 0x24: csrrw  x6, mscratch, x0 -> x6=0xA5A500FF, csr=0x00000000

    # --- Part B: CSRRS & CSRRC masks on mstatus + rs1 = x0 (no write) ---
    *li32(1, 0x00001800),                       # 0x28..0x2C: x1 = 0x00001800
    *li32(2, 0x00000088),                       # 0x30:       x2 = 0x00000088 (set bits 7, 3)
    csr_insn(CSR_MSTATUS, 1, 0x1, 0),           # 0x34: csrrw  x0, mstatus, x1  -> mstatus=0x00001800
    csr_insn(CSR_MSTATUS, 2, 0x2, 7),           # 0x38: csrrs  x7, mstatus, x2  -> x7=0x00001800, mstatus=0x00001888
    *li32(2, 0x00001008),                       # 0x3C..0x40: x2 = 0x00001008 (clear bits 12, 3)
    csr_insn(CSR_MSTATUS, 2, 0x3, 8),           # 0x44: csrrc  x8, mstatus, x2  -> x8=0x00001888, mstatus=0x00000880
    csr_insn(CSR_MSTATUS, 0, 0x2, 9),           # 0x48: csrrs  x9, mstatus, x0  -> x9=0x00000880, mstatus unchanged
    csr_insn(CSR_MSTATUS, 0, 0x3, 10),          # 0x4C: csrrc  x10, mstatus, x0 -> x10=0x00000880, mstatus unchanged

    # --- Part C: Immediate forms (CSRRWI, CSRRSI, CSRRCI), including uimm = 0 and 0x1F ---
    # Seed x19, x21, x31 (x10 is already 0x00000880) so GPRs at uimm indices hold non-zero data
    *li32(21, 0xDEADBEEF),                      # 0x50..0x54: seed x21 (uimm 0x15)
    *li32(19, 0xFFFFFFFF),                      # 0x58:       seed x19 (uimm 0x13)
    *li32(31, 0x80000000),                      # 0x5C:       seed x31 (uimm 0x1F)
    csr_insn(CSR_MSCRATCH, 0x15, 0x5, 11),      # 0x60: csrrwi x11, mscratch, 0x15 -> x11=0x00000000, csr=0x00000015
    csr_insn(CSR_MSCRATCH, 0x0A, 0x6, 12),      # 0x64: csrrsi x12, mscratch, 0x0A -> x12=0x00000015, csr=0x0000001F
    csr_insn(CSR_MSCRATCH, 0x13, 0x7, 13),      # 0x68: csrrci x13, mscratch, 0x13 -> x13=0x0000001F, csr=0x0000000C
    csr_insn(CSR_MSCRATCH, 0x00, 0x6, 14),      # 0x6C: csrrsi x14, mscratch, 0    -> x14=0x0000000C, csr=0x0000000C (no write)
    csr_insn(CSR_MSCRATCH, 0x00, 0x7, 15),      # 0x70: csrrci x15, mscratch, 0    -> x15=0x0000000C, csr=0x0000000C (no write)
    csr_insn(CSR_MSCRATCH, 0x1F, 0x5, 16),      # 0x74: csrrwi x16, mscratch, 0x1F -> x16=0x0000000C, csr=0x0000001F (zero-ext)
    csr_insn(CSR_MSCRATCH, 0x00, 0x5, 17),      # 0x78: csrrwi x17, mscratch, 0    -> x17=0x0000001F, csr=0x00000000 (writes 0)
    *li32(1, 0x12345660),                       # 0x7C..0x80: x1 = 0x12345660 (upper bits non-zero)
    csr_insn(CSR_MSCRATCH, 1,    0x1, 18),      # 0x84: csrrw  x18, mscratch, x1   -> x18=0x00000000, csr=0x12345660
    csr_insn(CSR_MSCRATCH, 0x1F, 0x6, 0),       # 0x88: csrrsi x0,  mscratch, 0x1F -> csr=0x1234567F (zero-ext set)
    csr_insn(CSR_MSCRATCH, 0x1F, 0x7, 19),      # 0x8C: csrrci x19, mscratch, 0x1F -> x19=0x1234567F, csr=0x12345660 (zero-ext clear)

    # --- Part D: Non-aliasing across all 5 writable CSRs (restoring mtvec = 0 for final ecall) ---
    *li32(1, 0x00000100),                       # 0x90:       x1 = 0x00000100
    csr_insn(CSR_MTVEC,    1, 0x1, 0),          # 0x94: csrrw  x0, mtvec, x1    -> mtvec=0x00000100
    *li32(1, 0x00000204),                       # 0x98:       x1 = 0x00000204
    csr_insn(CSR_MEPC,     1, 0x1, 0),          # 0x9C: csrrw  x0, mepc, x1     -> mepc=0x00000204
    *li32(1, 0x80000007),                       # 0xA0..0xA4: x1 = 0x80000007
    csr_insn(CSR_MCAUSE,   1, 0x1, 0),          # 0xA8: csrrw  x0, mcause, x1   -> mcause=0x80000007
    csr_insn(CSR_MSTATUS,  0, 0x2, 2),          # 0xAC: csrrs  x2,  mstatus, x0 -> x2=0x00000880
    csr_insn(CSR_MTVEC,    0, 0x5, 20),         # 0xB0: csrrwi x20, mtvec, 0    -> x20=0x00000100, mtvec=0
    csr_insn(CSR_MSCRATCH, 0, 0x2, 21),         # 0xB4: csrrs  x21, mscratch, x0-> x21=0x12345660
    csr_insn(CSR_MEPC,     0, 0x2, 22),         # 0xB8: csrrs  x22, mepc, x0    -> x22=0x00000204
    csr_insn(CSR_MCAUSE,   0, 0x2, 23),         # 0xBC: csrrs  x23, mcause, x0  -> x23=0x80000007

    # --- Part E: Read-only mhartid (0xF14) and misa (0x301) ---
    *li32(1, 0xFFFFFFFF),                       # 0xC0: x1 = 0xFFFFFFFF
    *li32(24, 0x777),                           # 0xC4: seed x24 non-zero before reading mhartid
    *li32(25, 0x777),                           # 0xC8: seed x25 non-zero before reading mhartid
    csr_insn(CSR_MHARTID,  1, 0x1, 24),         # 0xCC: csrrw  x24, mhartid, x1 -> x24=0x00000000, write ignored
    csr_insn(CSR_MHARTID,  0, 0x2, 25),         # 0xD0: csrrs  x25, mhartid, x0 -> x25=0x00000000
    csr_insn(CSR_MISA,     1, 0x1, 26),         # 0xD4: csrrw  x26, misa, x1    -> x26=0x40000100, write ignored
    csr_insn(CSR_MISA,     1, 0x3, 27),         # 0xD8: csrrc  x27, misa, x1    -> x27=0x40000100, clear ignored
    csr_insn(CSR_MISA,     0, 0x2, 28),         # 0xDC: csrrs  x28, misa, x0    -> x28=0x40000100

    # --- Part F: Read-as-zero CSR (satp = 0x180) and unlisted address (0x999) ---
    *li32(29, 0x777),                           # 0xE0: seed x29 non-zero
    *li32(30, 0x777),                           # 0xE4: seed x30 non-zero
    csr_insn(CSR_SATP,     1,    0x1, 29),      # 0xE8: csrrw  x29, satp, x1    -> x29=0x00000000, write ignored
    csr_insn(CSR_SATP,     0x1F, 0x6, 0),       # 0xEC: csrrsi x0,  satp, 0x1F  -> set ignored
    csr_insn(CSR_SATP,     0,    0x2, 30),      # 0xF0: csrrs  x30, satp, x0    -> x30=0x00000000 (reads back 0)
    csr_insn(0x999,        1,    0x1, 0),       # 0xF4: csrrw  x0,  0x999, x1   -> write ignored
    csr_insn(0x999,        0,    0x2, 31),      # 0xF8: csrrs  x31, 0x999, x0   -> x31=0x00000000 (overwrites 0x80000000)

    ECALL_INSTR,                                # 0xFC: ecall -> mtvec == 0 -> next_pc = 0 (halts)
]

RESET_FIRST_INSTR: list[int] = [
    i_type(1, 5, 0, 5),           # 0x00: addi x5, x5, 1 (0x00128293)
    ECALL_INSTR,                  # 0x04: ecall          (0x00000073)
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
    "test_csr_ops": TEST_CSR_OPS,
    "reset_first_instr": RESET_FIRST_INSTR,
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