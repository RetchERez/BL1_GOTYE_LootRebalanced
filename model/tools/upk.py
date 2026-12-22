import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

class R:
    def __init__(s, b, o=0): s.b=b; s.o=o
    def i32(s): v=struct.unpack_from('<i',s.b,s.o)[0]; s.o+=4; return v
    def u32(s): v=struct.unpack_from('<I',s.b,s.o)[0]; s.o+=4; return v
    def u16(s): v=struct.unpack_from('<H',s.b,s.o)[0]; s.o+=2; return v
    def i64(s): v=struct.unpack_from('<q',s.b,s.o)[0]; s.o+=8; return v
    def f32(s): v=struct.unpack_from('<f',s.b,s.o)[0]; s.o+=4; return v
    def fstr(s):
        n=s.i32()
        if n==0: return ''
        if n>0: v=s.b[s.o:s.o+n-1].decode('latin1'); s.o+=n; return v
        n=-n; v=s.b[s.o:s.o+2*n-2].decode('utf-16le'); s.o+=2*n; return v

class Pkg:
    def __init__(s, path, full=False):
        s.path=path; b=open(path,'rb').read(); s.b=b; r=R(b)
        assert r.u32()==0x9E2A83C1, 'bad tag'
        s.ver=r.u16(); s.lic=r.u16(); s.hdr=r.i32(); s.folder=r.fstr(); s.flags=r.u32()
        s.ncount=r.i32(); s.noff=r.i32(); s.ecount=r.i32(); s.eoff=r.i32(); s.icount=r.i32(); s.ioff=r.i32()
        s.dependsoff=r.i32()
        s.hdr_tail_off=r.o
        r.i32(); r.o+=16; ng=r.i32(); r.o+=12*ng
        s.engine=r.i32(); s.cooker=r.i32(); s.comp=r.u32(); nch=r.i32()
        chunks=[(r.i32(),r.i32(),r.i32(),r.i32()) for _ in range(nch)]
        s.chunks=chunks; s.raw=b; s.done=set()
        if s.comp:
            total=max(u+us for u,us,_,_ in chunks)
            buf=bytearray(total); buf[:chunks[0][0]]=b[:chunks[0][0]]
            s.b=buf; r.b=buf; b=buf
            need=s.dependsoff if s.dependsoff>0 else max(s.noff,s.eoff,s.ioff)+1
            s.ensure(0, total if full else need)
        # names
        # names
        r.o=s.noff; s.names=[]
        for _ in range(s.ncount):
            s.names.append(r.fstr()); r.o+=8  # flags
        r.o=s.ioff; s.imports=[]
        for _ in range(s.icount):
            cp=r.i32(); cpn=r.i32(); cn=r.i32(); cnn=r.i32(); outer=r.i32(); on=r.i32(); onn=r.i32()
            s.imports.append((cn,outer,on,onn))
        r.o=s.eoff; s.exports=[]
        for _ in range(s.ecount):
            cls=r.i32(); sup=r.i32(); outer=r.i32(); on=r.i32(); onn=r.i32(); arch=r.i32()
            oflags=r.i64(); size=r.i32(); off=r.i32(); eflags=r.u32()
            ngen=r.i32(); r.o+=4*ngen
            guid=r.b[r.o:r.o+16]; r.o+=16; pflags=r.u32()
            s.exports.append(dict(cls=cls,outer=outer,name=on,num=onn,size=size,off=off))
    def ensure(s, off, size):
        if not s.comp: return
        from lzo import lzo1x_decompress
        for ci,(uoff,usize,coff,csize) in enumerate(s.chunks):
            if ci in s.done or uoff+usize<=off or uoff>=off+size: continue
            cr=R(s.raw,coff); assert cr.u32()==0x9E2A83C1; bs=cr.i32(); ct=cr.i32(); ut=cr.i32()
            nb=(ut+bs-1)//bs; blocks=[(cr.i32(),cr.i32()) for _ in range(nb)]
            q=cr.o; data=bytearray()
            for cs,us in blocks:
                data+=lzo1x_decompress(s.raw[q:q+cs],us); q+=cs
            s.b[uoff:uoff+len(data)]=data; s.done.add(ci)
    def nm(s,i,num=0):
        n=s.names[i]; return n if num==0 else f'{n}_{num-1}'
    def objname(s, ref):
        if ref==0: return 'None'
        if ref>0:
            e=s.exports[ref-1]; base=s.nm(e['name'],e['num'])
            return (s.objname(e['outer'])+'.'+base) if e['outer'] else base
        im=s.imports[-ref-1]; base=s.nm(im[2],im[3])
        return (s.objname(im[1])+'.'+base) if im[1] else base
    def clsname(s, ref):
        if ref==0: return 'Class'
        if ref<0: return s.nm(s.imports[-ref-1][2])
        return s.nm(s.exports[ref-1]['name'])

if __name__=='__main__':
    p=Pkg(sys.argv[1])
    print('ver',p.ver,'lic',p.lic,'flags',hex(p.flags),'names',p.ncount,'exports',p.ecount,'imports',p.icount)
    print('hdr tail bytes', p.b[p.hdr_tail_off:p.hdr_tail_off+80].hex())
    for i,e in enumerate(p.exports[:int(sys.argv[2]) if len(sys.argv)>2 else 20]):
        print(i+1, p.clsname(e['cls']), p.objname(i+1), e['off'], e['size'])
