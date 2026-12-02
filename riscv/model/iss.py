from typing import NamedTuple
from riscv_decode import DecodedInstruction, decode, imm_i, imm_b, sign_extend

MASK32 = 0xFFFFFFFF


class RetireEntry(NamedTuple):
    pc: int
    instr: int
    rd: int
    rd_value: int
    next_pc: int


class ISS:
    # ------------------------------------------------------------------
    # Layer 1: Architectural State & Fetch/Decode
    # ------------------------------------------------------------------
    def __init__(self, imem: list[int], start_pc: int = 0) -> None:
        self.pc: int = start_pc & MASK32
        self.regs: list[int] = [0] * 32  # 32 unsigned 32-bit registers
        self.imem: list[int] = [w & MASK32 for w in imem]
        self.halted: bool = False

    def _fetch(self) -> int:
        if self.pc & 0x3:
            raise ValueError(f"Misaligned PC: 0x{self.pc:08X}")
        idx = self.pc >> 2
        if not (0 <= idx < len(self.imem)):
            raise IndexError(
                f"PC 0x{self.pc:08X} (word index {idx}) out of imem bounds (len={len(self.imem)})"
            )
        return self.imem[idx]

    # ------------------------------------------------------------------
    # Layer 2: Opcode Execution Helpers -> (write_rd, write_val, next_pc)
    # ------------------------------------------------------------------
    def _exec_op_imm(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        next_pc = (self.pc + 4) & MASK32
        rs1_u = self.regs[dec.rs1]
        imm = imm_i(word)                # Signed 12-bit Python int (-2048..2047)
        imm_masked = imm & MASK32        # Sign-extended to 32-bit unsigned
        shamt = imm & 0x1F               # Equivalent to dec.rs2

        if dec.funct3 == 0x0:            # ADDI (no funct7 check)
            val = (rs1_u + imm) & MASK32
        elif dec.funct3 == 0x2:          # SLTI (no funct7 check)
            val = (1 if sign_extend(rs1_u, 32) < imm else 0) & MASK32
        elif dec.funct3 == 0x3:          # SLTIU (no funct7 check)
            val = (1 if rs1_u < imm_masked else 0) & MASK32
        elif dec.funct3 == 0x4:          # XORI (no funct7 check)
            val = (rs1_u ^ imm_masked) & MASK32
        elif dec.funct3 == 0x6:          # ORI (no funct7 check)
            val = (rs1_u | imm_masked) & MASK32
        elif dec.funct3 == 0x7:          # ANDI (no funct7 check)
            val = (rs1_u & imm_masked) & MASK32
        elif dec.funct3 == 0x1 and dec.funct7 == 0x00:  # SLLI
            val = (rs1_u << shamt) & MASK32
        elif dec.funct3 == 0x5 and dec.funct7 == 0x00:  # SRLI
            val = (rs1_u >> shamt) & MASK32
        elif dec.funct3 == 0x5 and dec.funct7 == 0x20:  # SRAI
            val = (sign_extend(rs1_u, 32) >> shamt) & MASK32
        else:
            raise NotImplementedError(
                f"Unsupported I-type ALU funct3=0x{dec.funct3:X}, funct7=0x{dec.funct7:02X} "
                f"in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )
        return dec.rd, val, next_pc

    def _exec_op(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        next_pc = (self.pc + 4) & MASK32
        rs1_u = self.regs[dec.rs1]
        rs2_u = self.regs[dec.rs2]
        shamt = rs2_u & 0x1F

        if dec.funct3 == 0x0 and dec.funct7 == 0x00:    # ADD
            val = (rs1_u + rs2_u) & MASK32
        elif dec.funct3 == 0x0 and dec.funct7 == 0x20:  # SUB
            val = (rs1_u - rs2_u) & MASK32
        elif dec.funct3 == 0x1 and dec.funct7 == 0x00:  # SLL
            val = (rs1_u << shamt) & MASK32
        elif dec.funct3 == 0x2 and dec.funct7 == 0x00:  # SLT
            val = (1 if sign_extend(rs1_u, 32) < sign_extend(rs2_u, 32) else 0) & MASK32
        elif dec.funct3 == 0x3 and dec.funct7 == 0x00:  # SLTU
            val = (1 if rs1_u < rs2_u else 0) & MASK32
        elif dec.funct3 == 0x4 and dec.funct7 == 0x00:  # XOR
            val = (rs1_u ^ rs2_u) & MASK32
        elif dec.funct3 == 0x5 and dec.funct7 == 0x00:  # SRL
            val = (rs1_u >> shamt) & MASK32
        elif dec.funct3 == 0x5 and dec.funct7 == 0x20:  # SRA
            val = (sign_extend(rs1_u, 32) >> shamt) & MASK32
        elif dec.funct3 == 0x6 and dec.funct7 == 0x00:  # OR
            val = (rs1_u | rs2_u) & MASK32
        elif dec.funct3 == 0x7 and dec.funct7 == 0x00:  # AND
            val = (rs1_u & rs2_u) & MASK32
        else:
            raise NotImplementedError(
                f"Unsupported R-type funct3=0x{dec.funct3:X}, funct7=0x{dec.funct7:02X} "
                f"in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )
        return dec.rd, val, next_pc

    def _exec_branch(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        next_pc = (self.pc + 4) & MASK32
        if dec.funct3 == 0x4:  # BLT (signed comparison)
            rs1_signed = sign_extend(self.regs[dec.rs1], 32)
            rs2_signed = sign_extend(self.regs[dec.rs2], 32)
            if rs1_signed < rs2_signed:
                next_pc = (self.pc + imm_b(word)) & MASK32
        else:
            raise NotImplementedError(
                f"Unsupported branch funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )
        return 0, 0, next_pc

    def _exec_system(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        next_pc = (self.pc + 4) & MASK32
        if word == 0x00000073:  # ECALL (imm12=0, rs1=0, funct3=0, rd=0)
            self.halted = True
        else:
            raise NotImplementedError(
                f"Unsupported SYSTEM instruction 0x{word:08X} at PC 0x{self.pc:08X}"
            )
        return 0, 0, next_pc

    # ------------------------------------------------------------------
    # Layer 3: Step Dispatch, State Commit & Retire Log
    # ------------------------------------------------------------------
    def step(self) -> RetireEntry:
        pc = self.pc
        word = self._fetch()
        dec = decode(word)

        if dec.opcode == 0x13:    # OP-IMM
            write_rd, write_val, next_pc = self._exec_op_imm(word, dec)
        elif dec.opcode == 0x33:  # OP
            write_rd, write_val, next_pc = self._exec_op(word, dec)
        elif dec.opcode == 0x63:  # BRANCH
            write_rd, write_val, next_pc = self._exec_branch(word, dec)
        elif dec.opcode == 0x73:  # SYSTEM
            write_rd, write_val, next_pc = self._exec_system(word, dec)
        else:
            raise NotImplementedError(
                f"Unsupported opcode=0x{dec.opcode:02X} in word 0x{word:08X} at PC 0x{pc:08X}"
            )

        # Enforce retire & architectural x0 convention:
        # Non-writing instructions and any write targeting x0 report rd=0, rd_value=0
        if write_rd == 0:
            retire_rd = 0
            retire_val = 0
        else:
            retire_rd = write_rd
            retire_val = write_val
            self.regs[retire_rd] = retire_val

        self.pc = next_pc

        # Architectural 32-bit unsigned & x0 invariants
        assert self.regs[0] == 0 and all(0 <= r <= MASK32 for r in self.regs)
        assert 0 <= self.pc <= MASK32

        return RetireEntry(pc, word, retire_rd, retire_val, next_pc)

    def run(self, max_steps: int = 1000) -> list[RetireEntry]:
        log: list[RetireEntry] = []
        for _ in range(max_steps):
            if self.halted:
                break
            log.append(self.step())
        else:
            if not self.halted:
                raise RuntimeError(
                    f"ISS exceeded max_steps={max_steps} without halting (last PC=0x{self.pc:08X})"
                )
        return log