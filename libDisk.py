import os

BLOCKSIZE = 256

_disks = {}
_next_id = 0


def openDisk(filename, nBytes):
    global _next_id

    if nBytes > 0:
        if nBytes % BLOCKSIZE != 0:
            return -1
        f = open(filename, "wb+")
        f.write(b"\x00" * nBytes)
        f.flush()
        num_blocks = nBytes // BLOCKSIZE
    elif nBytes == 0:
        if not os.path.exists(filename):
            return -1
        f = open(filename, "rb+")
        f.seek(0, 2)
        num_blocks = f.tell() // BLOCKSIZE
        f.seek(0)
    else:
        return -1

    did = _next_id
    _next_id += 1
    _disks[did] = (f, num_blocks)
    return did


def readBlock(disk, bNum):
    if disk not in _disks or bNum < 0 or bNum >= _disks[disk][1]:
        return -1, None
    _disks[disk][0].seek(bNum * BLOCKSIZE)
    data = _disks[disk][0].read(BLOCKSIZE)
    return 0, bytearray(data.ljust(BLOCKSIZE, b"\x00"))


def writeBlock(disk, bNum, block):
    if disk not in _disks or bNum < 0 or bNum >= _disks[disk][1]:
        return -1
    buf = bytearray(BLOCKSIZE)
    buf[: len(block)] = block[:BLOCKSIZE]
    _disks[disk][0].seek(bNum * BLOCKSIZE)
    _disks[disk][0].write(bytes(buf))
    _disks[disk][0].flush()
    return 0


def closeDisk(disk):
    if disk not in _disks:
        return -1
    _disks[disk][0].close()
    del _disks[disk]
    return 0
