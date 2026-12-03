    addi x5, x0, 1
    addi x6, x0, 0
    addi x7, x0, 11
loop:
    bge  x5, x7, exit
    add  x6, x6, x5
    addi x5, x5, 1
    jal  x0, loop
exit:
    addi a0, x0, 10
    ecall