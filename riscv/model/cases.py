"""Shared RV32I ALU and branch test vectors for ISS unit tests and .mem generation."""

from __future__ import annotations

from riscv_encode import i_type, r_type

# (name, instruction word, x1 value, x2 value, expected x3)
ALU_CASES: list[tuple[str, int, int, int, int]] = [
    ("add 0x80000000 + 1",           r_type(0x00, 2, 1, 0x0, 3),   0x80000000, 0x00000001, 0x80000001),
    ("add wrap 0xFFFFFFFF + 0x1F",   r_type(0x00, 2, 1, 0x0, 3),   0xFFFFFFFF, 0x0000001F, 0x0000001E),
    ("add wrap 0xFFFFFFFF + 1",      r_type(0x00, 2, 1, 0x0, 3),   0xFFFFFFFF, 0x00000001, 0x00000000),
    ("add signed overflow",          r_type(0x00, 2, 1, 0x0, 3),   0x7FFFFFFF, 0x00000001, 0x80000000),

    ("sub underflow",                r_type(0x20, 2, 1, 0x0, 3),   0x80000000, 0x00000001, 0x7FFFFFFF),
    ("sub wrap",                     r_type(0x20, 2, 1, 0x0, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFE0),

    ("sll shift out msb",            r_type(0x00, 2, 1, 0x1, 3),   0x80000000, 0x00000001, 0x00000000),
    ("sll 0xFFFFFFFF by 31",         r_type(0x00, 2, 1, 0x1, 3),   0xFFFFFFFF, 0x0000001F, 0x80000000),
    ("sll ignores upper rs2 bits",   r_type(0x00, 2, 1, 0x1, 3),   0x00000001, 0xFFFFFF20, 0x00000001),

    ("slt 0x80000000 < 1",           r_type(0x00, 2, 1, 0x2, 3),   0x80000000, 0x00000001, 0x00000001),
    ("slt 0xFFFFFFFF < 0x1F",        r_type(0x00, 2, 1, 0x2, 3),   0xFFFFFFFF, 0x0000001F, 0x00000001),
    ("slt signed false",             r_type(0x00, 2, 1, 0x2, 3),   0x00000001, 0xFFFFFFFF, 0x00000000),

    ("sltu 0x80000000 < 1",          r_type(0x00, 2, 1, 0x3, 3),   0x80000000, 0x00000001, 0x00000000),
    ("sltu 0xFFFFFFFF < 0x1F",       r_type(0x00, 2, 1, 0x3, 3),   0xFFFFFFFF, 0x0000001F, 0x00000000),
    ("sltu unsigned true",           r_type(0x00, 2, 1, 0x3, 3),   0x00000001, 0x80000000, 0x00000001),

    ("xor 0x80000000 ^ 1",           r_type(0x00, 2, 1, 0x4, 3),   0x80000000, 0x00000001, 0x80000001),
    ("xor 0xFFFFFFFF ^ 0x1F",        r_type(0x00, 2, 1, 0x4, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFE0),

    ("srl 0x80000000 by 1",          r_type(0x00, 2, 1, 0x5, 3),   0x80000000, 0x00000001, 0x40000000),
    ("srl 0xFFFFFFFF by 31",         r_type(0x00, 2, 1, 0x5, 3),   0xFFFFFFFF, 0x0000001F, 0x00000001),

    ("sra 0x80000000 by 1",          r_type(0x20, 2, 1, 0x5, 3),   0x80000000, 0x00000001, 0xC0000000),
    ("sra 0xFFFFFFFF by 31",         r_type(0x20, 2, 1, 0x5, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFFF),

    ("or 0x80000000 | 1",            r_type(0x00, 2, 1, 0x6, 3),   0x80000000, 0x00000001, 0x80000001),
    ("or 0xFFFFFFFF | 0x1F",         r_type(0x00, 2, 1, 0x6, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFFF),

    ("and 0x80000000 & 1",           r_type(0x00, 2, 1, 0x7, 3),   0x80000000, 0x00000001, 0x00000000),
    ("and 0xFFFFFFFF & 0x1F",        r_type(0x00, 2, 1, 0x7, 3),   0xFFFFFFFF, 0x0000001F, 0x0000001F),

    # --- I-type ALU (opcode 0x13) ---
    ("addi bit30 set (1024)",        i_type(1024, 0, 0x0, 3),       0x00000000, 0x00000000, 0x00000400),
    ("addi wrap 0xFFFFFFFF + 1",     i_type(1,    1, 0x0, 3),       0xFFFFFFFF, 0x00000000, 0x00000000),
    ("addi wrap 0x7FFFFFFF + 1",     i_type(1,    1, 0x0, 3),       0x7FFFFFFF, 0x00000000, 0x80000000),
    ("slti negative < 0",            i_type(0,    1, 0x2, 3),       0xFFFFFFFF, 0x00000000, 0x00000001),
    ("sltiu imm=-1 with 0",          i_type(-1,   1, 0x3, 3),       0x00000000, 0x00000000, 0x00000001),
    ("sltiu imm=-1 with 0xFFFFFFFE", i_type(-1,   1, 0x3, 3),       0xFFFFFFFE, 0x00000000, 0x00000001),
    ("sltiu imm=-1 with 0xFFFFFFFF", i_type(-1,   1, 0x3, 3),       0xFFFFFFFF, 0x00000000, 0x00000000),
    ("xori not idiom (imm=-1)",      i_type(-1,   1, 0x4, 3),       0x12345678, 0x00000000, 0xEDCBA987),
    ("ori sign-extended imm",        i_type(-16,  1, 0x6, 3),       0x00000005, 0x00000000, 0xFFFFFFF5),
    ("andi sign-extended imm",       i_type(-16,  1, 0x7, 3),       0x1234567F, 0x00000000, 0x12345670),
    ("slli by 31",                   i_type(31,   1, 0x1, 3),       0x00000001, 0x00000000, 0x80000000),
    ("slli by 0",                    i_type(0,    1, 0x1, 3),       0x80000000, 0x00000000, 0x80000000),
    ("srli 0x80000000 by 31",        i_type(31,   1, 0x5, 3),       0x80000000, 0x00000000, 0x00000001),
    ("srli by 0",                    i_type(0,    1, 0x5, 3),       0x80000000, 0x00000000, 0x80000000),
    ("srai 0x80000000 by 31",        i_type(0x400 | 31, 1, 0x5, 3), 0x80000000, 0x00000000, 0xFFFFFFFF),
    ("srai by 0",                    i_type(0x400 | 0,  1, 0x5, 3), 0x80000000, 0x00000000, 0x80000000),
]

# (name, funct3, x1 value, x2 value, expected taken)
BRANCH_CASES: list[tuple[str, int, int, int, bool]] = [
    ("beq taken",                        0x0, 0x12345678, 0x12345678, True),
    ("beq not taken",                    0x0, 0x12345678, 0x12345679, False),
    ("bne taken",                        0x1, 0x12345678, 0x12345679, True),
    ("bne not taken",                    0x1, 0x12345678, 0x12345678, False),

    ("blt taken (-1 < 1 signed)",        0x4, 0xFFFFFFFF, 0x00000001, True),
    ("blt not taken (1 < -1 signed)",    0x4, 0x00000001, 0xFFFFFFFF, False),
    ("bge not taken (-1 >= 1 signed)",   0x5, 0xFFFFFFFF, 0x00000001, False),
    ("bge taken (1 >= -1 signed)",       0x5, 0x00000001, 0xFFFFFFFF, True),
    ("bltu not taken (0xFFFFFFFF < 1)",  0x6, 0xFFFFFFFF, 0x00000001, False),
    ("bltu taken (1 < 0xFFFFFFFF)",      0x6, 0x00000001, 0xFFFFFFFF, True),
    ("bgeu taken (0xFFFFFFFF >= 1)",     0x7, 0xFFFFFFFF, 0x00000001, True),
    ("bgeu not taken (1 >= 0xFFFFFFFF)", 0x7, 0x00000001, 0xFFFFFFFF, False),
]