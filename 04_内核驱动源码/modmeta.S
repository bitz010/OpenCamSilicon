.section .modinfo,"a",@progbits
  .asciz "license=GPL v2"
  .asciz "vermagic=5.15.197-android13-8-g57f014ab7710-dirty SMP preempt mod_unload modversions aarch64"
  .asciz "name=kprobe_pre_test"
  .asciz "intree=Y"
  .asciz "depends="

.section __versions,"a",@progbits
  .balign 8
  .quad 0x0222dd63
  .ascii "module_layout"
  .zero (56 - 13)
  .quad 0x92997ed8
  .ascii "_printk"
  .zero (56 - 7)
  .quad 0x0472cf3b
  .ascii "register_kprobe"
  .zero (56 - 15)
  .quad 0xeb78b1ed
  .ascii "unregister_kprobe"
  .zero (56 - 17)

.section .note.Linux,"a",@note
  .balign 4
  .long 6
  .long 1
  .long 0x100
  .asciz "Linux"
  .balign 4
  .byte 0
  .balign 4
  .long 6
  .long 4
  .long 0x101
  .asciz "Linux"
  .balign 4
  .long 1

.section .note.gnu.property,"a",@note
  .balign 8
  .long 4
  .long 16
  .long 5
  .asciz "GNU"
  .balign 8
  .long 0xc0000000
  .long 4
  .long 3
  .long 0

.section .gnu.linkonce.this_module,"aw",@progbits
  .balign 64
  .globl __this_module
  .type __this_module, @object
  .size __this_module, 960
__this_module:
  .zero 24
  .ascii "kprobe_pre_test"
  .zero (56 - 15)
  .zero (376 - 80)
  .quad init_module
  .zero (888 - 384)
  .quad cleanup_module
  .zero (960 - 896)
