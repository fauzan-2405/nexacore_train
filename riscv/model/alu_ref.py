from riscv_decode import sign_extend

MASK32 = 0xFFFFFFFF

# 4-bit ALU operation codes: {funct7[5], funct3[2:0]}
ALU_ADD  = 0x0  # 0b0000
ALU_SUB  = 0x8  # 0b1000
ALU_SLL  = 0x1  # 0b0001
ALU_SLT  = 0x2  # 0b0010
ALU_SLTU = 0x3  # 0b0011
ALU_XOR  = 0x4  # 0b0100
ALU_SRL  = 0x5  # 0b0101
ALU_SRA  = 0xD  # 0b1101
ALU_OR   = 0x6  # 0b0110
ALU_AND  = 0x7  # 0b0111


def alu_ref(alu_op: int, a: int, b: int) -> int:
    """Reference model for the 32-bit RV32I ALU.

    Takes a 4-bit `alu_op` and two 32-bit unsigned inputs `a` and `b`,
    returning a 32-bit unsigned result (or 0 for unassigned `alu_op` codes).
    """
    alu_op &= 0xF
    a &= MASK32
    b &= MASK32
    shamt = b & 0x1F

    if alu_op == ALU_ADD:
        res = a + b
    elif alu_op == ALU_SUB:
        res = a - b
    elif alu_op == ALU_SLL:
        res = a << shamt
    elif alu_op == ALU_SLT:
        res = 1 if sign_extend(a, 32) < sign_extend(b, 32) else 0
    elif alu_op == ALU_SLTU:
        res = 1 if a < b else 0
    elif alu_op == ALU_XOR:
        res = a ^ b
    elif alu_op == ALU_SRL:
        res = a >> shamt
    elif alu_op == ALU_SRA:
        res = sign_extend(a, 32) >> shamt
    elif alu_op == ALU_OR:
        res = a | b
    elif alu_op == ALU_AND:
        res = a & b
    else:
        res = 0

    return res & MASK32