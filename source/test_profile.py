"""Exercise the Windows profile implementation only inside private scratch folders."""
from contextlib import contextmanager
import ctypes as C
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import zlib

from test_boot import Profile

OK, RECOVERED, BUSY, INVALID, IO = range(5)


class Store:
    def __init__(self, directory):
        dll = self.dll = C.CDLL(str(directory.resolve()/'profile-store.dll'))
        dll.bs2_store_open.argtypes = [C.POINTER(C.c_void_p)]
        dll.bs2_store_current.argtypes = [C.c_void_p]
        dll.bs2_store_current.restype = C.POINTER(Profile)
        dll.bs2_store_commit.argtypes = [C.c_void_p, C.POINTER(Profile)]
        dll.bs2_store_close.argtypes = [C.c_void_p]
        dll.bs2_store_close.restype = None

    @contextmanager
    def opened(self, path, expected=OK):
        key = 'BS2_PROFILE_DIR'
        previous = os.environ.get(key)
        os.environ[key] = str(path.resolve())
        handle = C.c_void_p()
        try:
            status = self.dll.bs2_store_open(C.byref(handle))
            assert status==expected and bool(handle)==(status in (OK, RECOVERED)), (path, status, expected)
            yield handle
        finally:
            self.dll.bs2_store_close(handle)
            if previous is None:
                del os.environ[key]
            else:
                os.environ[key] = previous

    def current(self, handle):
        return Profile.from_buffer_copy(self.dll.bs2_store_current(handle).contents)

    def commit(self, handle, profile):
        return self.dll.bs2_store_commit(handle, profile)

    def round_trip(self, path, profile):
        with self.opened(path) as handle:
            assert self.commit(handle, profile)
        with self.opened(path) as handle:
            restored = self.current(handle)
            assert restored.contents()==profile.contents()
            return restored


def check(directory, root):
    store = Store(directory)
    path = root/'saves'
    a, b, temp = (path/name for name in ('profile-0.dat', 'profile-1.dat', 'profile.tmp'))
    p = Profile()
    p.files[0].name, p.files[0].size = b'../guest', 4
    p.files[0].data[:4] = b'test'
    p.files[2].name = b'empty'
    with store.opened(path) as handle:
        with store.opened(path, BUSY):
            pass
        assert not store.current(handle).contents()
        assert store.commit(handle, p) and a.exists() and not (root/'guest').exists()
        assert store.commit(handle, p) and not b.exists()
        first = a.read_bytes()
        p.files[0].data[0] = 88
        temp.mkdir()
        assert not store.commit(handle, p)
        assert store.current(handle).contents()[b'../guest']==b'test' and a.read_bytes()==first
        temp.rmdir()
        assert store.commit(handle, p) and b.exists()
        p.files[1].name = b'empty'
        assert not store.commit(handle, p)
        p.files[1].name = b''
        p.files[0].size = 32769
        assert not store.commit(handle, p)
        p.files[0].size = 4
    second = b.read_bytes()
    temp.write_bytes(second[:9])
    with store.opened(path) as handle:
        assert store.current(handle).contents()==p.contents()
    # Check both the checksum and structurally invalid records with valid checksums.
    def pack(body):
        return body+struct.pack('<I', zlib.crc32(body))
    for broken in (second[:18], second+b'!', second[:5]+b'!'+second[6:],
                   pack(second[:13]+struct.pack('<I', 32769)+second[17:-4]),
                   pack(second[:-4]+second[12:-4]), pack(second[:12]+b'\0'*5)):
        b.write_bytes(broken)
        with store.opened(path, RECOVERED) as handle:
            assert store.current(handle).contents()=={b'../guest': b'test', b'empty': b''}
    with store.opened(path, RECOVERED) as handle:
        assert store.commit(handle, p)
    assert a.read_bytes()==first and b.read_bytes()==second
    a.write_bytes(b'broken')
    with store.opened(path, RECOVERED) as handle:
        assert store.current(handle).contents()==p.contents()
    b.write_bytes(b'broken')
    with store.opened(path, INVALID):
        pass
    assert a.read_bytes()==b.read_bytes()==b'broken'
    with store.opened(b, IO):
        pass
    # Maximum count, length, file size and embedded NULs in contents.
    full = Profile()
    for i, entry in enumerate(full.files):
        entry.name = str(i).zfill(63).encode()
        entry.size = len(entry.data)
        entry.data[-1] = i
    store.round_trip(root/'full', full)
    print('Profile locking, replacement, failed writes, bounds, fallback and recovery passed.')


if __name__=='__main__':
    directory = Path(sys.argv[1]).resolve()
    with TemporaryDirectory(dir=directory) as scratch:
        check(directory, Path(scratch))
