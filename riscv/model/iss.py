from __future__ import annotations
from typing import Callable, NamedTuple
from riscv_decode import (
    DecodedInstruction,
    decode,
    imm_i,
    imm_s,
    imm_b,
    imm_u,
    imm_j,
    sign_extend,
)

MASK32 = 0xFFFFFFFF

# CSR Addresses (verified against the RISC-V Privileged Architecture Specification)
CSR_SATP     = 0x180
CSR_MSTATUS  = 0x300
CSR_MISA     = 0x301
CSR_MEDELEG  = 0x302
CSR_MIDELEG  = 0x303
CSR_MIE      = 0x304
CSR_MTVEC    = 0x305
CSR_MSCRATCH = 0x340
CSR_MEPC     = 0x341
CSR_MCAUSE   = 0x342
CSR_PMPCFG0  = 0x3A0
CSR_PMPADDR0 = 0x3B0
CSR_MHARTID  = 0xF14

# RV32I misa: MXL=1 in bits [31:30] (0x40000000) | bit 8 'I' (0x00000100)
MISA_VALUE = 0x40000100

WRITABLE_CSRS = frozenset({
    CSR_MSTATUS,
    CSR_MTVEC,
    CSR_MSCRATCH,
    CSR_MEPC,
    CSR_MCAUSE,
})

READ_AS_ZERO_CSRS = frozenset({
    CSR_SATP,
    CSR_MEDELEG,
    CSR_MIDELEG,
    CSR_MIE,
    CSR_PMPCFG0,
    CSR_PMPADDR0,
})

ECALL_INSTR    = 0x00000073
EBREAK_INSTR   = 0x00100073
MRET_INSTR     = 0x30200073
MCAUSE_ECALL_M = 11


class RetireEntry(NamedTuple):
    pc: int
    instr: int
    rd: int
    rd_value: int
    next_pc: int
    mem_we: int = 0
    mem_addr: int = 0
    mem_data: int = 0


class ISS:
    # ------------------------------------------------------------------
    # Layer 1: Architectural State, Memory/CSR Helpers & Fetch/Decode
    # ------------------------------------------------------------------
    def __init__(self, imem: list[int], start_pc: int = 0) -> None:
        self.pc: int = start_pc & MASK32
        self.regs: list[int] = [0] * 32  # 32 unsigned 32-bit registers
        self.imem: list[int] = [w & MASK32 for w in imem]
        self.dmem: dict[int, int] = {}   # Byte-addressed data memory: addr -> byte (0..255)
        for i, word in enumerate(self.imem):
            self._write_mem(4 * i, 4, word)
        self.csrs: dict[int, int] = {
            CSR_MSTATUS:  0,
            CSR_MISA:     MISA_VALUE,
            CSR_MTVEC:    0,
            CSR_MSCRATCH: 0,
            CSR_MEPC:     0,
            CSR_MCAUSE:   0,
            CSR_MHARTID:  0,
        }
        self.halted: bool = False

        # Per-step store retire tracking
        self._step_mem_we: int = 0
        self._step_mem_addr: int = 0
        self._step_mem_data: int = 0

        self._dispatch: dict[int, Callable[[int, DecodedInstruction], tuple[int, int, int]]] = {
            0x13: self._exec_op_imm,
            0x33: self._exec_op,
            0x37: self._exec_lui_auipc,
            0x17: self._exec_lui_auipc,
            0x6F: self._exec_jal,
            0x67: self._exec_jalr,
            0x63: self._exec_branch,
            0x03: self._exec_load,
            0x23: self._exec_store,
            0x0F: self._exec_fence,
            0x73: self._exec_system,
        }

    def _read_csr(self, csr_addr: int) -> int:
        """Read a 12-bit CSR address; read-as-zero and unlisted CSRs return 0."""
        return self.csrs.get(csr_addr & 0xFFF, 0) & MASK32

    def _write_csr(self, csr_addr: int, value: int) -> None:
        """Write to a writable CSR; read-only, read-as-zero, and unlisted CSRs ignore writes."""
        csr_addr &= 0xFFF
        if csr_addr in WRITABLE_CSRS:
            self.csrs[csr_addr] = value & MASK32

    def _fetch(self) -> int:
        if self.pc & 0x3:
            raise ValueError(f"Misaligned PC: 0x{self.pc:08X}")
        idx = self.pc >> 2
        if not (0 <= idx < len(self.imem)):
            raise IndexError(
                f"PC 0x{self.pc:08X} (word index {idx}) out of imem bounds (len={len(self.imem)})"
            )
        return self.imem[idx]

    def _check_alignment(self, addr: int, size: int) -> None:
        if size == 2 and (addr & 0x1):
            raise ValueError(f"Misaligned halfword access at address 0x{addr:08X}")
        if size == 4 and (addr & 0x3):
            raise ValueError(f"Misaligned word access at address 0x{addr:08X}")

    def _read_mem(self, addr: int, size: int) -> int:
        """Read `size` bytes (1, 2, or 4) little-endian as an unsigned integer."""
        addr &= MASK32
        self._check_alignment(addr, size)
        val = 0
        for i in range(size):
            byte_addr = (addr + i) & MASK32
            val |= (self.dmem.get(byte_addr, 0) & 0xFF) << (8 * i)
        return val

    def _write_mem(self, addr: int, size: int, value: int) -> None:
        """Write the lowest `size` bytes (1, 2, or 4) of `value` little-endian."""
        addr &= MASK32
        self._check_alignment(addr, size)
        for i in range(size):
            byte_addr = (addr + i) & MASK32
            self.dmem[byte_addr] = (value >> (8 * i)) & 0xFF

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

    def _exec_lui_auipc(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        next_pc = (self.pc + 4) & MASK32
        u_val = imm_u(word)
        if dec.opcode == 0x37:    # LUI
            val = u_val & MASK32
        elif dec.opcode == 0x17:  # AUIPC
            val = (self.pc + u_val) & MASK32
        else:
            raise NotImplementedError(
                f"Unexpected opcode 0x{dec.opcode:02X} in _exec_lui_auipc for word 0x{word:08X}"
            )
        return dec.rd, val, next_pc

    def _exec_jal(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        link_val = (self.pc + 4) & MASK32
        next_pc = (self.pc + imm_j(word)) & MASK32
        return dec.rd, link_val, next_pc

    def _exec_jalr(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        if dec.funct3 != 0x0:
            raise NotImplementedError(
                f"Unsupported JALR funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )
        link_val = (self.pc + 4) & MASK32
        # Clear LSB per RISC-V spec: target = (rs1 + imm_i) & ~1
        next_pc = ((self.regs[dec.rs1] + imm_i(word)) & ~1) & MASK32
        return dec.rd, link_val, next_pc

    def _exec_branch(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        rs1_u = self.regs[dec.rs1]
        rs2_u = self.regs[dec.rs2]
        rs1_s = sign_extend(rs1_u, 32)
        rs2_s = sign_extend(rs2_u, 32)

        branch_cond = {
            0x0: rs1_u == rs2_u,  # BEQ
            0x1: rs1_u != rs2_u,  # BNE
            0x4: rs1_s < rs2_s,   # BLT
            0x5: rs1_s >= rs2_s,  # BGE
            0x6: rs1_u < rs2_u,   # BLTU
            0x7: rs1_u >= rs2_u,  # BGEU
        }

        if dec.funct3 not in branch_cond:
            raise NotImplementedError(
                f"Unsupported branch funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )

        if branch_cond[dec.funct3]:
            next_pc = (self.pc + imm_b(word)) & MASK32
        else:
            next_pc = (self.pc + 4) & MASK32
        return 0, 0, next_pc

    def _exec_load(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        next_pc = (self.pc + 4) & MASK32
        addr = (self.regs[dec.rs1] + imm_i(word)) & MASK32

        if dec.funct3 == 0x0:    # LB (sign-extend 8-bit)
            raw = self._read_mem(addr, 1)
            val = sign_extend(raw, 8) & MASK32
        elif dec.funct3 == 0x1:  # LH (sign-extend 16-bit)
            raw = self._read_mem(addr, 2)
            val = sign_extend(raw, 16) & MASK32
        elif dec.funct3 == 0x2:  # LW (32-bit)
            val = self._read_mem(addr, 4) & MASK32
        elif dec.funct3 == 0x4:  # LBU (zero-extend 8-bit)
            val = self._read_mem(addr, 1) & MASK32
        elif dec.funct3 == 0x5:  # LHU (zero-extend 16-bit)
            val = self._read_mem(addr, 2) & MASK32
        else:
            raise NotImplementedError(
                f"Unsupported LOAD funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )
        return dec.rd, val, next_pc

    def _exec_store(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        next_pc = (self.pc + 4) & MASK32
        addr = (self.regs[dec.rs1] + imm_s(word)) & MASK32
        rs2_u = self.regs[dec.rs2]

        if dec.funct3 == 0x0:    # SB
            size, mask = 1, 0xFF
        elif dec.funct3 == 0x1:  # SH
            size, mask = 2, 0xFFFF
        elif dec.funct3 == 0x2:  # SW
            size, mask = 4, MASK32
        else:
            raise NotImplementedError(
                f"Unsupported STORE funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )

        store_data = rs2_u & mask
        self._write_mem(addr, size, store_data)

        self._step_mem_we = 1
        self._step_mem_addr = addr
        self._step_mem_data = store_data
        return 0, 0, next_pc

    def _exec_fence(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        if dec.funct3 != 0x0:
            raise NotImplementedError(
                f"Unsupported MISC-MEM funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{self.pc:08X}"
            )
        return 0, 0, (self.pc + 4) & MASK32
    
    def _exec_system(self, word: int, dec: DecodedInstruction) -> tuple[int, int, int]:
        # Privileged instructions (funct3 == 000): ECALL and MRET; EBREAK stays unsupported
        if dec.funct3 == 0x0:
            if word == ECALL_INSTR:
                self.csrs[CSR_MEPC] = self.pc & MASK32
                self.csrs[CSR_MCAUSE] = MCAUSE_ECALL_M
                next_pc = self._read_csr(CSR_MTVEC)
                return 0, 0, next_pc
            if word == MRET_INSTR:
                next_pc = self._read_csr(CSR_MEPC)
                return 0, 0, next_pc
            raise NotImplementedError(
                f"Unsupported SYSTEM instruction 0x{word:08X} at PC 0x{self.pc:08X}"
            )

        # Zicsr instructions (funct3 in 001, 010, 011, 101, 110, 111)
        if dec.funct3 in (0x1, 0x2, 0x3, 0x5, 0x6, 0x7):
            next_pc = (self.pc + 4) & MASK32
            csr_addr = (word >> 20) & 0xFFF
            old_val = self._read_csr(csr_addr)
            src = self.regs[dec.rs1] if dec.funct3 in (0x1, 0x2, 0x3) else dec.rs1  # zimm[4:0]

            if dec.funct3 in (0x1, 0x5):          # CSRRW / CSRRWI (always writes CSR)
                self._write_csr(csr_addr, src)
            elif dec.funct3 in (0x2, 0x6):        # CSRRS / CSRRSI (writes only if rs1/zimm != 0)
                if dec.rs1 != 0:
                    self._write_csr(csr_addr, old_val | src)
            elif dec.funct3 in (0x3, 0x7):        # CSRRC / CSRRCI (writes only if rs1/zimm != 0)
                if dec.rs1 != 0:
                    self._write_csr(csr_addr, old_val & (~src & MASK32))

            return dec.rd, old_val, next_pc

        raise NotImplementedError(
            f"Unsupported SYSTEM funct3=0x{dec.funct3:X} in word 0x{word:08X} at PC 0x{self.pc:08X}"
        )

    # ------------------------------------------------------------------
    # Layer 3: Step Dispatch, State Commit & Retire Log
    # ------------------------------------------------------------------
    def step(self) -> RetireEntry:
        pc = self.pc
        word = self._fetch()
        dec = decode(word)

        self._step_mem_we = 0
        self._step_mem_addr = 0
        self._step_mem_data = 0

        handler = self._dispatch.get(dec.opcode)
        if handler is None:
            raise NotImplementedError(
                f"Unsupported opcode=0x{dec.opcode:02X} in word 0x{word:08X} at PC 0x{pc:08X}"
            )

        write_rd, write_val, next_pc = handler(word, dec)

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
        if next_pc == 0:
            self.halted = True

        # Architectural 32-bit unsigned & x0 invariants
        assert self.regs[0] == 0 and all(0 <= r <= MASK32 for r in self.regs)
        assert 0 <= self.pc <= MASK32

        return RetireEntry(
            pc,
            word,
            retire_rd,
            retire_val,
            next_pc,
            self._step_mem_we,
            self._step_mem_addr,
            self._step_mem_data,
        )

    def run(self, max_steps: int = 1000, tohost: int | None = None) -> list[RetireEntry]:
        tohost_addr = (tohost & MASK32) if tohost is not None else None
        log: list[RetireEntry] = []
        for _ in range(max_steps):
            if self.halted:
                break
            entry = self.step()
            log.append(entry)
            if tohost_addr is not None and entry.mem_we == 1 and entry.mem_addr == tohost_addr:
                self.halted = True
                break
        else:
            if not self.halted:
                raise RuntimeError(
                    f"ISS exceeded max_steps={max_steps} without halting (last PC=0x{self.pc:08X})"
                )
        return log