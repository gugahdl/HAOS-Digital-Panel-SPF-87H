"""Patch B: brilho 0 pelo USB = tela DESLIGADA de verdade (backlight e LCD).

Repete a sequencia do "Imagem aut. Lig./Deslig." (8003c794 / 8003c630), testada pelo usuario no
Mini Monitor:
  desligar: 80016410(0x40); 8001642c(0x80); 8003819c   (GPIO0=0 + LCD off)
  ligar:    80016410(0x80); 8001642c(0x40); 800380ec   (GPIO0=1, LCD on, tabela, aplica o brilho)
O bit 0x40 de 0x80197b18 (lido por 8001644c) diz se a tela esta desligada.

Gancho: no tratamento do frame tipo 05 (800b04e4), 'jal 80005c04' vira 'jal 80002190'. O delay slot
(sb a0,0x20(v1) -> 0x80197990) continua igual, entao o brilho ja esta salvo quando o codigo novo roda.
Codigo novo: na "Auto ISP" morta em 80002190..80002243 (nada no firmware aponta para la).
Boot e menu de atualizacao ficam identicos ao original.

uso: python -I patchB.py <original 1007.isp> <saida.isp>
"""
import sys, struct

R = dict(zero=0, v0=2, v1=3, a0=4, sp=29, ra=31)
BASE = 0x80002190
HOOK = 0x800b04e4

def addiu(rt, rs, imm): return (0x09 << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xffff)
def sw(rt, off, base):  return (0x2b << 26) | (R[base] << 21) | (R[rt] << 16) | (off & 0xffff)
def lw(rt, off, base):  return (0x23 << 26) | (R[base] << 21) | (R[rt] << 16) | (off & 0xffff)
def jal(t):             return (0x03 << 26) | ((t >> 2) & 0x3ffffff)
def jr(rs):             return (R[rs] << 21) | 0x08
NOP = 0

def assemble(prog):
    labels, pc = {}, BASE
    for it in prog:
        if isinstance(it, str): labels[it] = pc
        else: pc += 4
    out, pc = [], BASE
    for it in prog:
        if isinstance(it, str): continue
        if isinstance(it, tuple):                       # ('beq'|'bne', rs, rt, label)
            op, rs, rt, lab = it
            off = (labels[lab] - (pc + 4)) >> 2
            w = ((4 if op == 'beq' else 5) << 26) | (R[rs] << 21) | (R[rt] << 16) | (off & 0xffff)
        else:
            w = it
        out.append(w); pc += 4
    return out

PROG = [
    addiu('sp', 'sp', -0x18),
    sw('ra', 0x10, 'sp'),
    ('bne', 'a0', 'zero', 'on'),        # brilho > 0 -> ligar/aplicar
    NOP,
    # brilho 0: desligar (se ainda nao estiver)
    jal(0x8001644c), addiu('a0', 'zero', 0x40),
    ('bne', 'v0', 'zero', 'done'), NOP,
    jal(0x80016410), addiu('a0', 'zero', 0x40),
    jal(0x8001642c), addiu('a0', 'zero', 0x80),
    jal(0x8003819c), NOP,
    ('beq', 'zero', 'zero', 'done'), NOP,
    'on',
    jal(0x8001644c), addiu('a0', 'zero', 0x40),
    ('beq', 'v0', 'zero', 'apply'), NOP,  # tela ligada: so aplica o brilho
    jal(0x80016410), addiu('a0', 'zero', 0x80),
    jal(0x8001642c), addiu('a0', 'zero', 0x40),
    jal(0x800380ec), NOP,                 # liga e aplica o brilho de 0x80197990
    ('beq', 'zero', 'zero', 'done'), NOP,
    'apply',
    jal(0x80005c04), NOP,
    'done',
    lw('ra', 0x10, 'sp'), NOP,
    jr('ra'), addiu('sp', 'sp', 0x18),
]

def main(src, dst):
    b = bytearray(open(src, 'rb').read())
    F = lambda v: v - 0x7ffffff0
    rd = lambda v: struct.unpack('>I', b[F(v):F(v) + 4])[0]
    assert b[:4] == b'MPAP'
    assert rd(HOOK) == 0x0c001701, hex(rd(HOOK))          # jal 80005c04
    assert rd(BASE) == 0x9382004a, hex(rd(BASE))          # lbu v0,0x4a(gp) (inicio da Auto ISP morta)
    code = assemble(PROG)
    assert BASE + 4 * len(code) <= 0x80002244, 'nao cabe'
    for i, w in enumerate(code):
        b[F(BASE + 4 * i):F(BASE + 4 * i) + 4] = struct.pack('>I', w)
    b[F(HOOK):F(HOOK) + 4] = struct.pack('>I', jal(BASE))
    ln, = struct.unpack('>I', b[8:12])
    s = sum(struct.unpack('>%dI' % (ln // 4), bytes(b[0x20:0x20 + ln]))) & 0xffffffff
    b[0x10:0x14] = struct.pack('>I', (-s) & 0xffffffff)
    open(dst, 'wb').write(b)
    print(f'{len(code)} instrucoes em {BASE:08x}..{BASE + 4 * len(code) - 4:08x}; '
          f'novo checksum MPAP {b[0x10:0x14].hex()}')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
