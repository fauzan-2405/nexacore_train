from typing import NamedTuple
from riscv_decode import decode, imm_i, imm_b, sign_extend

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
    # Layer 2 & 3: Execute by Opcode & Retire Log Entry
    # ------------------------------------------------------------------
    def step(self) -> RetireEntry:
        pc = self.pc
        word = self._fetch()
        dec = decode(word)

        next_pc = (pc + 4) & MASK32
        write_rd = 0
        write_val = 0

        if dec.opcode == 0x13:  # OP-IMM (I-type ALU)
            if dec.funct3 == 0x0:  # ADDI
                write_rd = dec.rd
                write_val = (self.regs[dec.rs1] + imm_i(word)) & MASK32
            else:
                raise NotImplementedError(
                    f"Unsupported I-type ALU funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{pc:08X}"
                )

        elif dec.opcode == 0x33:  # OP (R-type ALU)
            if dec.funct3 == 0x0 and dec.funct7 == 0x00:  # ADD
                write_rd = dec.rd
                write_val = (self.regs[dec.rs1] + self.regs[dec.rs2]) & MASK32
            else:
                raise NotImplementedError(
                    f"Unsupported R-type funct3=0x{dec.funct3:X}, funct7=0x{dec.funct7:02X} "
                    f"in word 0x{word:08X} at PC 0x{pc:08X}"
                )

        elif dec.opcode == 0x63:  # BRANCH
            if dec.funct3 == 0x4:  # BLT (signed comparison)
                rs1_signed = sign_extend(self.regs[dec.rs1], 32)
                rs2_signed = sign_extend(self.regs[dec.rs2], 32)
                if rs1_signed < rs2_signed:
                    next_pc = (pc + imm_b(word)) & MASK32
            else:
                raise NotImplementedError(
                    f"Unsupported branch funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{pc:08X}"
                )

        elif dec.opcode == 0x73:  # SYSTEM
            if word == 0x00000073:  # ECALL (imm12=0, rs1=0, funct3=0, rd=0)
                self.halted = True
            else:
                raise NotImplementedError(
                    f"Unsupported SYSTEM instruction 0x{word:08X} at PC 0x{pc:08X}"
                )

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