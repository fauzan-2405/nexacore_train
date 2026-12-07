"""Generate test vectors for the RISC-V branch comparator."""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Iterable, Iterator, List, Sequence, Tuple

from branch_ref import branch_ref

ALL_FUNCT3: Tuple[int, ...] = (0b000, 0b001, 0b010, 0b011, 0b100, 0b101, 0b110, 0b111)

CORNER_PAIRS: Tuple[Tuple[int, int], ...] = (
    # Equal operands (zero, positive, negative, max unsigned)
    (0x00000000, 0x00000000),
    (0x00000001, 0x00000001),
    (0x80000000, 0x80000000),
    (0x7FFFFFFF, 0x7FFFFFFF),
    (0xFFFFFFFF, 0xFFFFFFFF),
    # 0xFFFFFFFF (-1 signed / 2**32 - 1 unsigned) vs 1 in both orders
    (0xFFFFFFFF, 0x00000001),
    (0x00000001, 0xFFFFFFFF),
    # 0x80000000 (INT32_MIN) vs 0x7FFFFFFF (INT32_MAX) in both orders
    (0x80000000, 0x7FFFFFFF),
    (0x7FFFFFFF, 0x80000000),
)


def _fmt_u32(val: int) -> str:
    return f"0x{val & 0xFFFFFFFF:08X}"


def _fmt_funct3(fn: int) -> str:
    return f"{fn & 0x7:03b}"


def iter_vectors(
    num_random: int = 128,
    seed: int = 20261207,
    funct3_values: Sequence[int] = ALL_FUNCT3,
    corner_pairs: Sequence[Tuple[int, int]] = CORNER_PAIRS,
) -> Iterator[str]:
    """Yield formatted lines: `<funct3> <a> <b> <expected>`."""
    for a, b in corner_pairs:
        for fn in funct3_values:
            exp = branch_ref(fn, a, b)
            yield f"{_fmt_funct3(fn)} {_fmt_u32(a)} {_fmt_u32(b)} {exp}"

    rng = random.Random(seed)
    for _ in range(num_random):
        a = rng.randrange(0, 0x100000000)
        b = rng.randrange(0, 0x100000000)
        for fn in funct3_values:
            exp = branch_ref(fn, a, b)
            yield f"{_fmt_funct3(fn)} {_fmt_u32(a)} {_fmt_u32(b)} {exp}"


def generate_vectors(
    num_random: int = 128,
    seed: int = 20261207,
) -> List[str]:
    """Return all vector lines as a list of strings."""
    return list(iter_vectors(num_random=num_random, seed=seed))


def write_vectors(
    output_path: Path,
    num_random: int = 128,
    seed: int = 20261207,
) -> int:
    """Write vectors to `output_path` and return the number of lines written."""
    lines: Iterable[str] = iter_vectors(num_random=num_random, seed=seed)
    count = 0
    with output_path.open("w", encoding="utf-8", newline="\n") as fh:
        for line in lines:
            fh.write(f"{line}\n")
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate branch comparator test vectors.")
    parser.add_argument("-o", "--output", type=Path, default=Path("branch_vectors.txt"))
    parser.add_argument("-n", "--num-random", type=int, default=128)
    parser.add_argument("--seed", type=int, default=20261207)
    args = parser.parse_args()

    total = write_vectors(args.output, num_random=args.num_random, seed=args.seed)
    print(f"Wrote {total} vectors to {args.output} (seed={args.seed})")


if __name__ == "__main__":
    main()