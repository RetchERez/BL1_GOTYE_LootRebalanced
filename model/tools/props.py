import struct, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from upk import Pkg, R

def is_name(p, i): return 0 <= i < len(p.names)

def try_tags(p, b, o, end, depth):
    """Parse tagged props from o until None. Return (list, newoffset) or None if not plausible."""
    out=[]
    r=R(b,o)
    while r.o+8<=end:
        ni=r.i32(); nn=r.i32()
        if not is_name(p,ni): return None
        name=p.nm(ni,nn)
        if name=='None': return out, r.o
        if r.o+16>end: return None
        ti=r.i32(); r.i32()
        if not is_name(p,ti): return None
        typ=p.names[ti]
        if not typ.endswith('Property'): return None
        size=r.i32(); idx=r.i32()
        sname=None
        if typ=='StructProperty':
            si=r.i32(); r.i32(); sname=p.names[si] if is_name(p,si) else '?'
        if typ=='ByteProperty':
            # BL1E tags carry the enum name (8 bytes) before the value
            ei=r.i32(); r.i32(); sname=p.names[ei] if is_name(p,ei) else None
        if typ=='BoolProperty':
            v=r.i32(); out.append((name,idx,typ,v)); continue
        if size<0 or r.o+size>end: return None
        data=b[r.o:r.o+size]; vo=r.o; r.o+=size
        out.append((name,idx,typ,decode(p,b,vo,size,typ,sname,depth)))
    return None

def objref(p,v):
    try: return p.objname(v)
    except Exception: return f'#{v}'

def decode(p,b,o,size,typ,sname,depth):
    if typ=='IntProperty': return struct.unpack_from('<i',b,o)[0]
    if typ=='FloatProperty': return round(struct.unpack_from('<f',b,o)[0],6)
    if typ in ('ObjectProperty','ClassProperty','ComponentProperty','InterfaceProperty'):
        return objref(p,struct.unpack_from('<i',b,o)[0])
    if typ=='NameProperty':
        i,n=struct.unpack_from('<ii',b,o); return p.nm(i,n) if is_name(p,i) else '?'
    if typ=='ByteProperty':
        if size==1: return b[o]
        i,n=struct.unpack_from('<ii',b,o); return p.nm(i,n) if is_name(p,i) else b[o:o+size].hex()
    if typ in ('StrProperty',): return R(b,o).fstr()
    if typ=='StructProperty':
        t=try_tags(p,b,o,o+size,depth+1)
        if t and t[1]==o+size: return {'struct':sname,'v':t[0]}
        if size%4==0 and size<=32: return {'struct':sname,'raw_f':[round(x,4) for x in struct.unpack_from('<%df'%(size//4),b,o)]}
        return {'struct':sname,'hex':b[o:o+size].hex()}
    if typ=='ArrayProperty':
        n=struct.unpack_from('<i',b,o)[0]; q=o+4; e=o+size
        if n==0: return []
        # try struct elements
        items=[]; ok=True
        for _ in range(n):
            t=try_tags(p,b,q,e,depth+1)
            if not t: ok=False; break
            items.append(t[0]); q=t[1]
        if ok and q==e: return items
        if (size-4)==4*n:
            vals=struct.unpack_from('<%di'%n,b,o+4)
            return ['ref:'+objref(p,v) if v!=0 else 'None' for v in vals]
        return {'n':n,'hex':b[o+4:e].hex()}
    return b[o:o+size].hex()

def export_props(p, idx):
    e=p.exports[idx]; o=e['off']; end=o+e['size']
    p.ensure(o, e['size'])
    t=try_tags(p,p.b,o+4,end,0)  # skip NetIndex
    if t is None: return None, None
    return t[0], p.b[t[1]:end]

def flat(v, pre=''):
    if isinstance(v,list):
        for i,x in enumerate(v):
            if isinstance(x,tuple):
                name,idx,typ,val=x
                yield from flat(val, f'{pre}.{name}' + (f'[{idx}]' if idx else ''))
            else:
                yield from flat(x, f'{pre}[{i}]')
    elif isinstance(v,dict) and 'v' in v:
        yield from flat(v['v'], pre)
    else:
        yield pre, v

if __name__=='__main__':
    p=Pkg(sys.argv[1]); name=sys.argv[2]
    for i in range(len(p.exports)):
        if p.objname(i+1)==name:
            props,tail=export_props(p,i)
            for k,v in flat(props): print(k,'=',v)
            print('tail',len(tail) if tail is not None else None)
