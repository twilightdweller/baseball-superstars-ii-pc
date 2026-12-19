"""Check the Windows executable's embedded data, app icon and Explorer metadata."""
import ctypes as C
from pathlib import Path
import struct
import sys
import zipfile


def api(dll, name, result, *args):
    func = getattr(dll, name)
    func.restype, func.argtypes = result, args
    return func


ptr, number, string = C.c_void_p, C.c_uint, C.c_wchar_p
kernel = C.WinDLL('kernel32', use_last_error=True)
version = C.WinDLL('version', use_last_error=True)
load = api(kernel, 'LoadLibraryExW', ptr, string, ptr, number)
free = api(kernel, 'FreeLibrary', C.c_int, ptr)
find = api(kernel, 'FindResourceW', ptr, ptr, ptr, ptr)
size = api(kernel, 'SizeofResource', number, ptr, ptr)
data = api(kernel, 'LoadResource', ptr, ptr, ptr)
lock = api(kernel, 'LockResource', ptr, ptr)
info_size = api(version, 'GetFileVersionInfoSizeW', number, string, ptr)
info = api(version, 'GetFileVersionInfoW', C.c_int, string, number, number, ptr)
query = api(version, 'VerQueryValueW', C.c_int, ptr, string, ptr, ptr)


def check(exe, apk, build):
    assert exe.name == 'BaseballSuperstarsII.exe'
    n = info_size(str(exe), None)
    buf = C.create_string_buffer(n)
    assert n and info(str(exe), 0, n, buf)
    for key, expected in [('FileDescription', 'Baseball Superstars II'),
                          ('ProductName', 'Baseball Superstars II'), ('OriginalFilename', exe.name)]:
        result, length = ptr(), number()
        assert query(buf, '\\StringFileInfo\\040904B0\\' + key, C.byref(result), C.byref(length)), key
        assert C.wstring_at(result) == expected, key

    # Map resources as data without running any code in the game.
    image = load(str(exe), None, 0x22)
    assert image, C.get_last_error()

    def resource(kind, index):
        item = find(image, index, kind)
        assert item, (kind, index)
        address = lock(data(image, item))
        assert address, (kind, index)
        return C.string_at(address, size(image, item))

    try:
        for index, name in enumerate(('program-data', 'program-assets', 'program-audio'), 101):
            content = (build / (name + '.bin')).read_bytes()
            assert content and resource(10, index) == content, name
        icons = resource(14, 1)
        assert struct.unpack_from('<HHH', icons) == (0, 1, 3)
        with zipfile.ZipFile(apk) as archive:
            for i, density in enumerate(('ldpi', 'mdpi', 'hdpi')):
                index = struct.unpack_from('<H', icons, 6 + i*14 + 12)[0]
                assert resource(3, index) == archive.read(f'res/drawable-{density}/icon_global.png')
    finally:
        free(image)
    print('Game title, filename, three icon sizes, startup data, assets and audio passed.')


if __name__ == '__main__':
    check(*(Path(name).resolve() for name in sys.argv[1:]))
