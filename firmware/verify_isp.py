"""Emula a verificacao do firmware (rotina 80023a18): para cada secao MPAP/MPRS,
s = cabecalho[0x10] + soma(palavras BE de 32 bits do payload) ; aceita se s == 0 (mod 2^32).
Exige as duas secoes."""
import sys, struct, re
for fn in sys.argv[1:]:
    b = open(fn,'rb').read(); ok = {}
    for m in re.finditer(rb'MP(AP|RS)', b):
        s0 = m.start(); tag = b[s0:s0+4].decode()
        if tag in ok: continue
        ln, = struct.unpack('>I', b[s0+8:s0+12]); ck, = struct.unpack('>I', b[s0+16:s0+20])
        s = (ck + sum(struct.unpack('>%dI' % (ln//4), b[s0+0x20:s0+0x20+ln]))) & 0xffffffff
        ok[tag] = (s == 0)
    print(fn.split('/')[-1], ok, 'ACEITO' if ok.get('MPAP') and ok.get('MPRS') else 'RECUSADO')
