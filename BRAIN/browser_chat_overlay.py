"""Trusted native, click-through chat peek above the sibling WebView2 HWND.

No chat is sent to the remote document. Render only two bounded plain-text
messages into a per-pixel alpha Windows layered window owned by the host.
"""
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

MAX_TEXT=900

def normalize_messages(messages):
    if not isinstance(messages,list):return []
    return [(('Você' if r['role']=='user' else 'BRAINNET'),r['text'][:MAX_TEXT])
            for r in messages[-2:] if isinstance(r,dict) and r.get('role') in ('user','ai')
            and isinstance(r.get('text'),str) and r['text'].strip()]


def render_messages(messages,width,height,font=None):
    """Transparent canvas with translucent, bottom-aligned message bubbles."""
    image=Image.new('RGBA',(width,height),(0,0,0,0))
    draw=ImageDraw.Draw(image)
    if font is None:
        try:font=ImageFont.truetype(str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'segoeui.ttf'),15)
        except OSError:font=ImageFont.load_default()
    pad=10;line_h=23;available=max(1,(height-2*pad)//line_h)
    bubbles=[]
    rows=normalize_messages(messages)
    for role,text in rows:
        lines=[role]
        line=''
        for word in text.split():
            candidate=(line+' '+word).strip()
            if draw.textlength(candidate,font=font)>width-4*pad:
                if line:lines.append(line)
                line=''
                for char in word:
                    if line and draw.textlength(line+char,font=font)>width-4*pad:
                        lines.append(line);line=''
                    line+=char
            else:line=candidate
        if line:lines.append(line)
        quota=max(1,min((available-3)//max(1,len(rows)),9))
        if len(lines)>quota:
            lines=lines[:quota];lines[-1]=lines[-1][:max(0,len(lines[-1])-2)]+'…'
        bubbles.append((role,lines))
    total=sum(len(lines)*line_h+2*pad+6 for _,lines in bubbles)
    y=max(2,height-total-4)
    for role,lines in bubbles:
        bh=len(lines)*line_h+2*pad
        bw=min(width-4,max(100,int(max(draw.textlength(line,font=font) for line in lines))+2*pad))
        x=width-bw-2
        draw.rounded_rectangle((x,y,x+bw,y+bh),radius=11,
            fill=(29,40,49,212) if role=='Você' else (20,23,29,220),
            outline=(100,150,165,138),width=1)
        for idx,line in enumerate(lines):
            draw.text((x+pad,y+pad+idx*line_h),line,font=font,
                      fill=(135,231,250,240) if idx==0 else (248,248,248,240))
        y+=bh+6
    return image


class BLEND(C.Structure):
    _fields_=[('op',C.c_ubyte),('flags',C.c_ubyte),('alpha',C.c_ubyte),('format',C.c_ubyte)]


class BITMAPINFOHEADER(C.Structure):
    _fields_=[('size',W.DWORD),('width',W.LONG),('height',W.LONG),('planes',W.WORD),
              ('bits',W.WORD),('compression',W.DWORD),('image_size',W.DWORD),
              ('xppm',W.LONG),('yppm',W.LONG),('used',W.DWORD),('important',W.DWORD)]


class NativeChatOverlay:
    def __init__(self):
        self.hwnd=None;self.owner=None;self.signature=None
        u=self.u=C.WinDLL('user32',use_last_error=True)
        g=self.g=C.WinDLL('gdi32',use_last_error=True)
        handle=W.HANDLE
        u.CreateWindowExW.argtypes=[W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,C.c_int,C.c_int,C.c_int,C.c_int,W.HWND,W.HMENU,W.HINSTANCE,W.LPVOID]
        u.CreateWindowExW.restype=W.HWND
        u.GetForegroundWindow.restype=W.HWND
        u.IsWindow.argtypes=[W.HWND];u.IsWindow.restype=W.BOOL
        u.IsIconic.argtypes=[W.HWND];u.IsIconic.restype=W.BOOL
        u.ShowWindow.argtypes=[W.HWND,C.c_int];u.ShowWindow.restype=W.BOOL
        u.DestroyWindow.argtypes=[W.HWND];u.DestroyWindow.restype=W.BOOL
        u.GetDC.argtypes=[W.HWND];u.GetDC.restype=W.HDC
        u.ReleaseDC.argtypes=[W.HWND,W.HDC];u.ReleaseDC.restype=C.c_int
        u.UpdateLayeredWindow.argtypes=[W.HWND,W.HDC,C.POINTER(W.POINT),C.POINTER(W.SIZE),W.HDC,C.POINTER(W.POINT),W.DWORD,C.POINTER(BLEND),W.DWORD]
        u.UpdateLayeredWindow.restype=W.BOOL
        g.CreateCompatibleDC.argtypes=[W.HDC];g.CreateCompatibleDC.restype=W.HDC
        g.CreateDIBSection.argtypes=[W.HDC,C.POINTER(BITMAPINFOHEADER),W.UINT,C.POINTER(C.c_void_p),handle,W.DWORD]
        g.CreateDIBSection.restype=handle
        g.SelectObject.argtypes=[W.HDC,handle];g.SelectObject.restype=handle
        g.DeleteObject.argtypes=[handle];g.DeleteObject.restype=W.BOOL
        g.DeleteDC.argtypes=[W.HDC];g.DeleteDC.restype=W.BOOL

    def hide(self):
        if self.hwnd and self.u.IsWindow(self.hwnd):self.u.ShowWindow(self.hwnd,0)
        self.signature=None

    def close(self):
        if self.hwnd and self.u.IsWindow(self.hwnd):self.u.DestroyWindow(self.hwnd)
        self.hwnd=None;self.signature=None

    def update(self,form,control,messages):
        clean=normalize_messages(messages)
        owner=int(form.Handle.ToInt64())
        if not clean or not control.Visible or self.u.IsIconic(owner) or self.u.GetForegroundWindow()!=owner:
            self.hide();return 'HIDDEN'
        from System.Drawing import Point
        origin=control.PointToScreen(Point(0,0))
        cw,ch=int(control.ClientSize.Width),int(control.ClientSize.Height)
        if cw<300 or ch<160:self.hide();return 'TOO_SMALL'
        width=min(360,max(240,int(cw*.34)));height=min(ch-24,490)
        x=int(origin.X)+cw-width-12;y=int(origin.Y)+ch-height-12
        signature=(owner,x,y,width,height,tuple(clean))
        if self.signature==signature and self.hwnd and self.u.IsWindow(self.hwnd):return 'VISIBLE'
        if self.owner!=owner or not self.hwnd or not self.u.IsWindow(self.hwnd):
            self.close()
            # WS_EX_LAYERED | TRANSPARENT | NOACTIVATE | TOOLWINDOW. Owned,
            # never globally topmost; mouse events pass through this window.
            self.hwnd=self.u.CreateWindowExW(0x00080000|0x20|0x08000000|0x80,
                'STATIC','BRAINNET chat peek',0x80000000,x,y,width,height,owner,None,None,None)
            self.owner=owner
            if not self.hwnd:raise OSError(C.get_last_error(),'CreateWindowExW')
        image=render_messages(messages,width,height)
        self.present_image(image,x,y)
        self.signature=signature
        return 'VISIBLE'

    def present_image(self,image,x,y):
        width,height=image.size
        # UpdateLayeredWindow requires premultiplied BGRA.
        raw=bytearray(image.tobytes('raw','BGRA'))
        for i in range(0,len(raw),4):
            a=raw[i+3]
            raw[i]=raw[i]*a//255;raw[i+1]=raw[i+1]*a//255;raw[i+2]=raw[i+2]*a//255
        screen=self.u.GetDC(None);dc=None;bitmap=None;old=None
        try:
            if not screen:raise OSError('GetDC')
            dc=self.g.CreateCompatibleDC(screen)
            if not dc:raise OSError('CreateCompatibleDC')
            header=BITMAPINFOHEADER(C.sizeof(BITMAPINFOHEADER),width,-height,1,32,0,len(raw),0,0,0,0)
            bits=C.c_void_p()
            bitmap=self.g.CreateDIBSection(dc,C.byref(header),0,C.byref(bits),None,0)
            if not bitmap or not bits.value:raise OSError('CreateDIBSection')
            C.memmove(bits.value,bytes(raw),len(raw))
            old=self.g.SelectObject(dc,bitmap)
            if not old:raise OSError('SelectObject')
            pos=W.POINT(x,y);size=W.SIZE(width,height);src=W.POINT(0,0);blend=BLEND(0,0,255,1)
            if not self.u.UpdateLayeredWindow(self.hwnd,screen,C.byref(pos),C.byref(size),dc,C.byref(src),0,C.byref(blend),2):
                raise OSError(C.get_last_error(),'UpdateLayeredWindow')
            self.u.ShowWindow(self.hwnd,4) # SW_SHOWNOACTIVATE
        finally:
            if old and dc:self.g.SelectObject(dc,old)
            if bitmap:self.g.DeleteObject(bitmap)
            if dc:self.g.DeleteDC(dc)
            if screen:self.u.ReleaseDC(None,screen)
