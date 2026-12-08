SECTIONS {
  .plt : { BYTE(0) }
  .init.plt : { BYTE(0) }
  .text.ftrace_trampoline : { BYTE(0) }
  .text : {
    *(.text .text.*)
  }
  .rodata : {
    *(.rodata .rodata.*)
  }
  .data : {
    *(.data .data.*)
  }
  .bss : {
    *(.bss .bss.* COMMON)
  }
  .modinfo : { *(.modinfo) }
  __versions : ALIGN(8) { *(__versions) }
  .gnu.linkonce.this_module : ALIGN(64) { *(.gnu.linkonce.this_module) }
  .note.Linux : ALIGN(4) { *(.note.Linux) }
  .note.gnu.property : ALIGN(8) { *(.note.gnu.property) }
  /DISCARD/ : { *(.eh_frame .eh_frame.* .note.GNU-stack .comment .llvm_addrsig) }
}
