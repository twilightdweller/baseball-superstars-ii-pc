"""Drawing shortcuts exclusively for the long, opt-in career test."""
import ctypes as C
from io import BytesIO

from elftools.elf.elffile import ELFFile


def raster_mask(apk):
    """Exclude pixel operations only. Keep the game, input and draw handlers running."""
    elf = ELFFile(BytesIO(apk.read('lib/armeabi/libgameDSO.so')))
    # Line drawing, fills, font pixels, motion/zoom blur, perspective, image blits.
    routines = {0x7df64,0x188af0,0x191050,0xed4f4,0xed83c,0x1315a0,
                0x132528,0x13258c,0x1a8448,0x1babb0}
    for symbol in elf.get_section_by_name('.dynsym').iter_symbols():
        name = symbol.name
        if ('DrawOP_' in name or name.startswith(('_Z20Screen_RGBBLEND16_16',
                                                  '_Z19Screen_FADEOUT16_16'))):
            address = symbol['st_value'] & ~1
            if 0x192600<=address<0x1ac000:
                routines.add(address)
    assert len(routines)==177
    mask = (C.c_ubyte*(0x1c0000//16))()
    for pc in routines:
        mask[pc>>4] |= 1<<((pc>>1)&7)
    return mask


def render_pixels(dll, program, mask, enabled):
    set_mask = dll.bs2_test_raster_mask
    set_mask.argtypes = [C.c_void_p,C.c_void_p,C.c_size_t]
    assert set_mask(program, None if enabled else mask, len(mask))==0
