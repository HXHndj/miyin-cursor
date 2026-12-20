"""Read-only Windows cursor loader smoke test. No scheme or registry changes."""
from pathlib import Path
import ctypes as c, json
from ctypes import wintypes as w
from struct import unpack_from
base=Path(__file__).resolve().parent/'export'
class Icon(c.Structure):
    _fields_=[('icon',w.BOOL),('x',w.DWORD),('y',w.DWORD),('mask',w.HBITMAP),('color',w.HBITMAP)]
u=c.WinDLL('user32',use_last_error=True)
g=c.WinDLL('gdi32')
u.LoadImageW.restype=w.HANDLE
u.LoadImageW.argtypes=[w.HINSTANCE,w.LPCWSTR,w.UINT,c.c_int,c.c_int,w.UINT]
u.GetIconInfo.argtypes=[w.HANDLE,c.POINTER(Icon)]
g.DeleteObject.argtypes=[w.HANDLE]
u.DestroyCursor.argtypes=[w.HANDLE]
g.GetObjectW.argtypes=[w.HANDLE,c.c_int,w.LPVOID]
total=0
for folder in ['cur','character-cur']+[f'fixed/{k}/{n}' for k in ['cur','character-cur'] for n in (128,96,64,48,32)]:
    files=list((base/folder).glob('*.cur'))
    assert len(files)==17
    for f in files:
        data=f.read_bytes()
        for i,n in enumerate([int(folder.split("/")[-1])] if folder.startswith("fixed/") else (128,96,64,48,32)):
            x,y=unpack_from('<HH',data,10+16*i)
            handle=u.LoadImageW(None,str(f),2,n,n,16)
            assert handle,(f,n,c.get_last_error())
            info=Icon()
            try:
                assert u.GetIconInfo(handle,c.byref(info))
                buf=c.create_string_buffer(64)
                assert g.GetObjectW(info.color,64,buf)
                assert unpack_from('<ii',buf.raw,4)==(n,n)
                assert (info.x,info.y)==(x,y),(f,n,x,y,info.x,info.y)
                total+=1
            finally:
                for obj in (info.mask,info.color):
                    if obj:g.DeleteObject(obj)
                u.DestroyCursor(handle)
print('Verified Windows dimensions and hotspots:',total)
