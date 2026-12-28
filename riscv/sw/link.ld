OUTPUT_ARCH( "riscv" )
ENTRY( _start )

SECTIONS
{
  . = 0x00000000;
  .text.init : { *(.text.init) }
  .text      : { *(.text) }
  . = ALIGN(16);
  .tohost    : { *(.tohost) }
  . = ALIGN(16);
  .data      : { *(.data) }
  .bss       : { *(.bss) }
  _end = .;
}