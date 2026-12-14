"""Check field compositing against the APK's RGB565 drawing primitives."""
import ctypes as C
from pathlib import Path
import struct
import sys
import zipfile

from PIL import Image, ImageChops
from extract_batting_art import SpriteSheet
from extract_simulation import machine
from extract_title import frames
from field_scene import SHEETS
from test_live_field import AtBat


class Art(C.Structure):
    _fields_ = [('index', C.c_void_p), ('blend', C.c_void_p), ('pixels', C.c_void_p),
                ('width', C.c_uint), ('count', C.c_uint)]


class Reference:
    def __init__(self, archive):
        self.arm = machine(archive)
        self.sheets = {key: SpriteSheet(archive, name) for key,name in SHEETS.items()}
        self.tiles = list(frames(archive.read('assets/stadium/defense.pzx')))
        palettes = archive.read('assets/defender.mpl')
        start, end = struct.unpack_from('<II', palettes, 2)
        self.uniform = palettes[start+1:end]
        self.calls = 0

    def draw(self, commands):
        canvas = Image.new('I;16', (480,320))
        for x,y,depth,sheet,frame,op,value in sorted(commands,key=lambda item:item[2]):
            if sheet == 11:
                self.part(canvas, self.tiles[frame], x, y, op==17, False, 0, 0)
                continue
            sprites = self.sheets[sheet]
            for index,dx,dy,attrs in sprites.parts(frame):
                item = sprites.source[index]
                if sheet == 7:
                    item = (*item[:3], self.uniform, item[4])
                mode, param = op, value
                if not mode:
                    for tag,code in ((102,1),(103,2),(110,11),(112,13)):
                        if tag in attrs:
                            mode, param = code, attrs[tag]
                self.part(canvas,item,x+dx,y+dy,3 in attrs,4 in attrs,mode,param)
        return Image.frombytes('RGB',canvas.size,canvas.tobytes(),'raw','BGR;16')

    def part(self, canvas, item, x, y, mirror, vertical, op, value):
        _,w,h,palette,payload = item
        if x+w<=0 or y+h<=0 or x>=480 or y>=320:
            return
        def transform(img):
            if mirror:
                img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if vertical:
                img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            return img
        # Transform the destination into source coordinates before the ARM blit.
        buf = transform(canvas.crop((x,y,x+w,y+h)))
        dst,src,pal = 0x700000,0x740000,0x780000
        assert 2*w*h<=src-dst and len(payload)<=pal-src
        self.arm.cpu.mem_write(dst,buf.tobytes())
        self.arm.cpu.mem_write(src,payload)
        self.arm.cpu.mem_write(pal,palette)
        routine = {0:0x1aaa78,1:0x1a3ce4,2:0x1a3864,11:0x1a78ec,13:0x1a7a9c}[op]
        self.arm.call(routine,dst,src,pal,0,value)
        buf = Image.frombytes('I;16',(w,h),bytes(self.arm.cpu.mem_read(dst,2*w*h)))
        canvas.paste(transform(buf),(x,y))
        self.calls += 1


def main(apk, library, directory):
    dll = C.CDLL(str(Path(library).resolve()))
    ptr = C.c_void_p
    dll.bs2_field_art_open.argtypes = [C.POINTER(Art),ptr,C.c_size_t]
    dll.bs2_field_paint.argtypes = [C.POINTER(Art),ptr,C.c_uint,ptr]
    dll.bs2_field_paint.restype = None
    dll.bs2_field_open.argtypes = [ptr,C.c_size_t]
    dll.bs2_field_open.restype = ptr
    dll.bs2_field_close.argtypes = [ptr]
    dll.bs2_field_close.restype = None
    dll.bs2_field_begin.argtypes = [ptr,C.POINTER(AtBat),C.c_int,C.c_uint]
    dll.bs2_field_tick.argtypes = [ptr,C.POINTER(AtBat)]
    dll.bs2_field_sprites.argtypes = [ptr,C.POINTER(ptr)]
    atlas = (directory/'field-atlas.bin').read_bytes()
    image = (directory/'field-native.bin').read_bytes()
    art = Art()
    assert dll.bs2_field_art_open(art,atlas,len(atlas)) == 0
    with zipfile.ZipFile(apk) as archive:
        ref = Reference(archive)
    pixels = C.create_string_buffer(480*320*4)
    compared = 0
    for group,slot in [(18,0),(16,7),(21,0)]:
        ab = AtBat()
        ab.play[0x12f] = ab.play[10] = 1
        ab.play[0x12d] = 9
        ab.slot = slot
        field = dll.bs2_field_open(image,len(image))
        assert field
        try:
            assert dll.bs2_field_begin(field,ab,group,0)==0
            for tick in range(1,601):
                result = dll.bs2_field_tick(field,ab)
                assert result>=0
                data = ptr()
                count = dll.bs2_field_sprites(field,data)
                assert count>0
                dll.bs2_field_paint(art,data,count,pixels)
                actual = Image.frombytes('RGB',(480,320),pixels.raw,'raw','BGRX')
                commands = struct.iter_unpack('<iii4H',C.string_at(data,count*20))
                expected = ref.draw(commands)
                diff = ImageChops.difference(expected,actual).getbbox()
                assert not diff,(group,tick,diff,expected.getpixel(diff[:2]),actual.getpixel(diff[:2]))
                compared += 1
                if result:
                    break
            else:
                raise AssertionError(('Unfinished field sequence',group,slot))
            print(f'Group {group} matched all {tick} frames.',flush=True)
        finally:
            dll.bs2_field_close(field)
    print(f'{compared} field views matched {ref.calls} original ARM blits, {480*320*compared:,} pixels.')


if __name__=='__main__':
    main(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
