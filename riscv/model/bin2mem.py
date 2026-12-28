"""Convert a raw little-endian RISC-V binary (.bin) into a Verilog $readmemh (.mem) file.

Reads raw bytes produced by `<prefix>objcopy -O binary <prog>.elf <prog>.bin`,
pads trailing bytes with 0x00 to a multiple of 4 bytes, unpacks each 4-byte chunk
as a 32-bit little-endian unsigned word, and writes one 8-digit uppercase hex word
per line.

Usage examples (from riscv/):
    python model/bin2mem.py sw/simple.bin -o tb/simple.mem
    python model/bin2mem.py sw/simple.bin tb/simple.mem
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


def bytes_to_words(data: bytes) -> list[int]:
    """Pad `data` with 0x00 bytes to a 4-byte boundary and unpack little-endian u32 words."""
    rem = len(data) % 4
    if rem != 0:
        data = data + (b"\x00" * (4 - rem))
    word_count = len(data) // 4
    return list(struct.unpack(f"<{word_count}I", data))


def bin2mem(bin_path: Path | str, mem_path: Path | str) -> list[int]:
    """Convert a .bin file into a .mem file and return the unpacked 32-bit words."""
    src = Path(bin_path)
    dst = Path(mem_path)

    raw = src.read_bytes()
    words = bytes_to_words(raw)

    dst.parent.mkdir(parents=True, exist_ok=True)
    if words:
        dst.write_text("\n".join(f"{w:08X}" for w in words) + "\n", encoding="utf-8")
    else:
        dst.write_text("", encoding="utf-8")
    return words


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert a raw little-endian .bin image to a Verilog $readmemh .mem file."
    )
    parser.add_argument(
        "input",
        type=Path,
        help="Input raw binary file (e.g., sw/simple.bin)",
    )
    parser.add_argument(
        "output_pos",
        nargs="?",
        type=Path,
        default=None,
        metavar="output",
        help="Optional output .mem path (or pass via -o/--output)",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_opt",
        type=Path,
        default=None,
        help="Output .mem path (default: input path with .mem suffix)",
    )
    args = parser.parse_args()

    if args.output_pos is not None and args.output_opt is not None:
        parser.error("Specify the output path either positionally or with -o/--output, not both.")

    out_path = args.output_opt or args.output_pos or args.input.with_suffix(".mem")

    if not args.input.is_file():
        parser.error(f"Input binary file not found: {args.input}")

    raw_len = args.input.stat().st_size
    words = bin2mem(args.input, out_path)
    padded_len = len(words) * 4
    pad_note = f" (padded from {raw_len} bytes)" if padded_len != raw_len else ""
    last_addr = max(0, (len(words) - 1) * 4)

    print(
        f"Wrote {len(words)} words ({padded_len} bytes{pad_note}, "
        f"0x000..0x{last_addr:03X}) to {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())