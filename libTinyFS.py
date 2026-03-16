import time
from libDisk import openDisk, readBlock, writeBlock, closeDisk, BLOCKSIZE
from TinyFSErrors import *

DEFAULT_DISK_SIZE = 10240
DEFAULT_DISK_NAME = "tinyFSDisk"
MAGIC = 0x5A
DATA_PER_BLOCK = BLOCKSIZE - 2

_mounted = None
_files = {}
_next_fd = 0

def _block(btype):
    b = bytearray(BLOCKSIZE)
    b[0], b[1] = MAGIC, btype
    return b


def _padname(name):
    return name.encode("ascii").ljust(8, b"\x00")[:8]

def _read_root():
    _, sb = readBlock(_mounted, 0)
    bnum = sb[2]
    _, root = readBlock(_mounted, bnum)
    return bnum, root


def _alloc():
    _, sb = readBlock(_mounted, 0)
    head = sb[3]
    if head == 0:
        return ERR_NOSPACE
    _, fb = readBlock(_mounted, head)
    sb[3] = fb[2]
    writeBlock(_mounted, 0, sb)
    return head

def _free(bNum):
    _, sb = readBlock(_mounted, 0)
    blk = _block(4)
    blk[2] = sb[3]
    writeBlock(_mounted, bNum, blk)
    sb[3] = bNum
    writeBlock(_mounted, 0, sb)


def _get_size(inode):
    return int.from_bytes(inode[10:12], "big")


def _set_size(inode, sz):
    inode[10:12] = sz.to_bytes(2, "big")


def _set_ts(inode, offset):
    inode[offset : offset + 4] = int(time.time()).to_bytes(4, "big")


def _nblocks(size):
    return (size + DATA_PER_BLOCK - 1) // DATA_PER_BLOCK if size > 0 else 0


def tfs_mkfs(filename=DEFAULT_DISK_NAME, nBytes=DEFAULT_DISK_SIZE):
    if nBytes <= 0 or nBytes % BLOCKSIZE != 0:
        return ERR_BADSIZE
    n = nBytes // BLOCKSIZE
    if n < 3:
        return ERR_BADSIZE

    disk = openDisk(filename, nBytes)
    if disk < 0:
        return disk

    sb = _block(1)
    sb[2], sb[3] = 1, 2
    writeBlock(disk, 0, sb)
    writeBlock(disk, 1, _block(2))

    for i in range(2, n):
        fb = _block(4)
        fb[2] = i + 1 if i + 1 < n else 0
        writeBlock(disk, i, fb)

    closeDisk(disk)
    return SUCCESS


def tfs_mount(filename=DEFAULT_DISK_NAME):
    global _mounted, _files, _next_fd

    if _mounted is not None:
        tfs_unmount()

    disk = openDisk(filename, 0)
    if disk < 0:
        return ERR_NOFILE

    err, sb = readBlock(disk, 0)
    if err < 0 or sb[0] != MAGIC:
        closeDisk(disk)
        return ERR_BADMAGIC

    _mounted, _files, _next_fd = disk, {}, 0
    return SUCCESS


def tfs_unmount():
    global _mounted, _files, _next_fd

    if _mounted is None:
        return ERR_NOMOUNT
    closeDisk(_mounted)
    _mounted, _files, _next_fd = None, {}, 0
    return SUCCESS


def tfs_open(name):
    global _next_fd

    if _mounted is None:
        return ERR_NOMOUNT
    if not (0 < len(name) <= 8):
        return ERR_NAMELONG

    rnum, root = _read_root()
    nb = _padname(name)
    inode_block = None

    for i in range(2, BLOCKSIZE - 7, 9):
        if root[i + 8] != 0 and root[i : i + 8] == nb:
            inode_block = root[i + 8]
            break

    if inode_block is None:
        inode_block = _alloc()
        if inode_block < 0:
            return inode_block

        inode = _block(2)
        inode[2:10] = nb
        _set_size(inode, 0)
        _set_ts(inode, 12)
        _set_ts(inode, 16)
        _set_ts(inode, 20)
        writeBlock(_mounted, inode_block, inode)

        added = False
        for i in range(2, BLOCKSIZE - 7, 9):
            if root[i] == 0 and root[i + 8] == 0:
                root[i : i + 8] = nb
                root[i + 8] = inode_block
                added = True
                break
        if not added:
            _free(inode_block)
            return ERR_NOSPACE

        writeBlock(_mounted, rnum, root)
    else:
        _, inode = readBlock(_mounted, inode_block)
        _set_ts(inode, 20)
        writeBlock(_mounted, inode_block, inode)

    fd = _next_fd
    _next_fd += 1
    _files[fd] = {"inode": inode_block, "fp": 0, "name": name}
    return fd


def tfs_close(fd):
    if fd not in _files:
        return ERR_BADFD
    del _files[fd]
    return SUCCESS


def tfs_write(fd, buffer, size):
    if _mounted is None:
        return ERR_NOMOUNT
    if fd not in _files:
        return ERR_BADFD

    info = _files[fd]
    _, inode = readBlock(_mounted, info["inode"])

    for i in range(_nblocks(_get_size(inode))):
        if inode[24 + i] != 0:
            _free(inode[24 + i])

    data = buffer.encode("ascii")[:size] if isinstance(buffer, str) else bytes(buffer[:size])
    needed = _nblocks(size)

    blocks = []
    for _ in range(needed):
        b = _alloc()
        if b < 0:
            for a in blocks:
                _free(a)
            return ERR_NOSPACE
        blocks.append(b)

    for idx, bnum in enumerate(blocks):
        start = idx * DATA_PER_BLOCK
        chunk = data[start : start + DATA_PER_BLOCK]
        db = _block(3)
        db[2 : 2 + len(chunk)] = chunk
        writeBlock(_mounted, bnum, db)

    _set_size(inode, size)
    _set_ts(inode, 16)
    _set_ts(inode, 20)
    inode[24:] = bytearray(BLOCKSIZE - 24)
    for i, bnum in enumerate(blocks):
        inode[24 + i] = bnum

    writeBlock(_mounted, info["inode"], inode)
    info["fp"] = 0
    return SUCCESS


def tfs_delete(fd):
    if _mounted is None:
        return ERR_NOMOUNT
    if fd not in _files:
        return ERR_BADFD

    info = _files[fd]
    _, inode = readBlock(_mounted, info["inode"])

    for i in range(_nblocks(_get_size(inode))):
        if inode[24 + i] != 0:
            _free(inode[24 + i])
    _free(info["inode"])

    rnum, root = _read_root()
    nb = _padname(info["name"])
    for i in range(2, BLOCKSIZE - 7, 9):
        if root[i : i + 8] == nb and root[i + 8] == info["inode"]:
            root[i : i + 9] = b"\x00" * 9
            break
    writeBlock(_mounted, rnum, root)

    del _files[fd]
    return SUCCESS


def tfs_readByte(fd):
    if _mounted is None:
        return ERR_NOMOUNT, None
    if fd not in _files:
        return ERR_BADFD, None

    info = _files[fd]
    _, inode = readBlock(_mounted, info["inode"])
    fp = info["fp"]

    if fp >= _get_size(inode):
        return ERR_EOF, None

    _set_ts(inode, 20)
    writeBlock(_mounted, info["inode"], inode)

    block_idx = fp // DATA_PER_BLOCK
    offset = fp % DATA_PER_BLOCK
    _, db = readBlock(_mounted, inode[24 + block_idx])

    info["fp"] = fp + 1
    return SUCCESS, db[2 + offset]


def tfs_seek(fd, offset):
    if _mounted is None:
        return ERR_NOMOUNT
    if fd not in _files:
        return ERR_BADFD

    _, inode = readBlock(_mounted, _files[fd]["inode"])
    if offset < 0 or offset > _get_size(inode):
        return ERR_SEEKOUT

    _files[fd]["fp"] = offset
    return SUCCESS


def tfs_readdir():
    if _mounted is None:
        return ERR_NOMOUNT, None

    _, root = _read_root()
    files = []
    for i in range(2, BLOCKSIZE - 7, 9):
        if root[i + 8] != 0 and root[i] != 0:
            files.append(root[i : i + 8].rstrip(b"\x00").decode("ascii"))
    return SUCCESS, files


def tfs_rename(old_name, new_name):
    if _mounted is None:
        return ERR_NOMOUNT
    if not (0 < len(new_name) <= 8):
        return ERR_NAMELONG

    rnum, root = _read_root()
    ob, nb = _padname(old_name), _padname(new_name)

    for i in range(2, BLOCKSIZE - 7, 9):
        if root[i + 8] != 0 and root[i : i + 8] == nb:
            return ERR_EXISTS

    inode_block = 0
    for i in range(2, BLOCKSIZE - 7, 9):
        if root[i + 8] != 0 and root[i : i + 8] == ob:
            root[i : i + 8] = nb
            inode_block = root[i + 8]
            break
    else:
        return ERR_NOTFOUND

    writeBlock(_mounted, rnum, root)

    _, inode = readBlock(_mounted, inode_block)
    inode[2:10] = nb
    _set_ts(inode, 16)
    writeBlock(_mounted, inode_block, inode)

    for f in _files.values():
        if f["name"] == old_name and f["inode"] == inode_block:
            f["name"] = new_name
    return SUCCESS


def tfs_stat(fd):
    if _mounted is None:
        return ERR_NOMOUNT, None
    if fd not in _files:
        return ERR_BADFD, None

    info = _files[fd]
    _, inode = readBlock(_mounted, info["inode"])

    return SUCCESS, {
        "name": info["name"],
        "size": _get_size(inode),
        "creation_time": time.ctime(int.from_bytes(inode[12:16], "big")),
        "modification_time": time.ctime(int.from_bytes(inode[16:20], "big")),
        "access_time": time.ctime(int.from_bytes(inode[20:24], "big")),
    }
