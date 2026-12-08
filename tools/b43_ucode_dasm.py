import struct, sys
d = open('/Volumes/nbsd63381/wifi-ref/fw/out/b43/ucode30_mimo.fw','rb').read()[8:]
N = len(d)//8
def opnd(o):
    if not o & 0x1000: return "[0x%03X]" % (o*1)  # shm word offset
    if (o & 0x1800) == 0x1800:
        v = o & 0x7ff
        return "0x%X" % v
    if (o & 0x1F80) == 0x1780: return "r%d" % (o & 0x3f)
    if (o & 0x1C00) == 0x1000: return "spr%03X" % (o & 0x3ff)
    if (o & 0x1C00) == 0x1400: return "[0x%02X,off%d]" % (o & 0x7f, (o>>7)&7)
    return "raw%04X" % o
names = {0x1C0:'add',0x1C2:'add.',0x1C1:'addc',0x1D0:'sub',0x1D2:'sub.',0x1D1:'subc',0x130:'orx?',0x160:'or',0x140:'and',0x170:'xor',0x120:'sr',0x110:'sl',0x1A0:'rl',0x1B0:'rr',0x150:'nand',0x101:'mul',
 0x040:'jand',0x041:'jnand',0x050:'js',0x051:'jns',0x0D0:'je',0x0D1:'jne',0x0D2:'jls',0x0D3:'jges',0x0D4:'jgs',0x0D5:'jles',0x0D6:'jdn',0x0D7:'jdpz',0x0D8:'jdp',0x0D9:'jdnz',0x0DA:'jl',0x0DB:'jge',0x0DC:'jg',0x0DD:'jle',
 0x002:'call',0x003:'ret',0x004:'calls',0x005:'rets',0x1E0:'tkip',0x001:'nap',0x000:'nop'}
def dis(i):
    t = d[8*i:8*i+8]
    cw = struct.unpack('>Q', t)[0]
    cw = ((cw >> 32) | (cw << 32)) & 0xffffffffffffffff
    op = (cw >> 39) & 0xfff; o = [(cw>>26)&0x1fff, (cw>>13)&0x1fff, cw&0x1fff]
    h = op & 0xf00
    if h in (0x200,0x300): s = "%s %d,%d %s,%s,%s" % ('srx' if h==0x200 else 'orx',(op>>4)&0xf, op&0xf, opnd(o[0]),opnd(o[1]),opnd(o[2]))
    elif h in (0x400,0x500): s = "%s %d,%d %s,%s -> L%03X" % ('jzx' if h==0x400 else 'jnzx',(op>>4)&0xf, op&0xf, opnd(o[0]),opnd(o[1]),o[2])
    elif h in (0x600,0x700): s = "%s cond 0x%02X %s,%s -> L%03X" % ('jnext' if h==0x600 else 'jext', op&0xff, opnd(o[0]),opnd(o[1]),o[2])
    elif op in names and names[op].startswith('j'): s = "%s %s,%s -> L%03X" % (names[op], opnd(o[0]),opnd(o[1]),o[2])
    elif op in (2,4): s = "%s lr%d -> L%03X (raw %x %x %x)" % (names[op], o[0], o[2], *o)
    else: s = "%s %s,%s,%s" % (names.get(op,'op%03X'%op), opnd(o[0]),opnd(o[1]),opnd(o[2]))
    return "L%03X: %016x  %s" % (i, cw, s)
print("insns", N)
for a in sys.argv[1:]:
    lo, hi = [int(x,16) for x in a.split('-')]
    for i in range(lo, hi+1): print(dis(i))
    print()
