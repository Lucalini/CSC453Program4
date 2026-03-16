import time
from libTinyFS import *


def read_file(fd):
    out = []
    while True:
        err, byte = tfs_readByte(fd)
        if err != 0:
            break
        out.append(chr(byte))
    return "".join(out)


def main():
    print("TinyFS Demonstration Program")

    print("\nCreating filesystem (10240 bytes / 40 blocks)")
    print("mkfs:", "OK" if tfs_mkfs("tinyFSDisk", DEFAULT_DISK_SIZE) == 0 else "FAIL")

    print("\nMounting")
    print("mount:", "OK" if tfs_mount("tinyFSDisk") == 0 else "FAIL")

    print("\nCreating and writing two files")
    fd1 = tfs_open("file1")
    fd2 = tfs_open("file2")
    print(f"opened file1 (fd={fd1}), file2 (fd={fd2})")

    msg1 = "Hello, TinyFS! This is file 1."
    msg2 = "Second file with different content."
    tfs_write(fd1, msg1, len(msg1))
    tfs_write(fd2, msg2, len(msg2))
    print("wrote data to both files")

    print("\nReading files back")
    tfs_seek(fd1, 0)
    print(f'  file1: "{read_file(fd1)}"')
    tfs_seek(fd2, 0)
    print(f'  file2: "{read_file(fd2)}"')

    print("Seek to offset 7 in file1")
    tfs_seek(fd1, 7)
    print(f'  file1[7:]: "{read_file(fd1)}"')

    print("\nOverwriting file1")
    new_msg = "Overwritten!"
    tfs_write(fd1, new_msg, len(new_msg))
    tfs_seek(fd1, 0)
    print(f'  file1: "{read_file(fd1)}"')

    print("\nMultiblock file (600 bytes = 3 data blocks)")
    fd3 = tfs_open("big")
    big_data = "A" * 600
    tfs_write(fd3, big_data, len(big_data))
    tfs_seek(fd3, 0)
    rb = read_file(fd3)
    print(f"  read back {len(rb)} bytes, matches: {rb == big_data}")

    print("\nDirectory listing Additional Feature: readdir")
    _, files = tfs_readdir()
    print(f"  files: {files}")

    print("\nRename file1 -> renamed1  Additional Feature: rename")
    tfs_rename("file1", "renamed1")
    _, files = tfs_readdir()
    print(f"  files: {files}")

    print("\nTimestamps Additional Feature: timestamps")
    _, stats = tfs_stat(fd1)
    for k, v in stats.items():
        print(f"  {k}: {v}")

    time.sleep(1)
    tfs_seek(fd1, 0)
    tfs_readByte(fd1)
    _, stats2 = tfs_stat(fd1)
    print(f"  access_time after 1s + readByte: {stats2['access_time']}")

    print("\nDeleting file2")
    tfs_delete(fd2)
    _, files = tfs_readdir()
    print(f"  files: {files}")

    print("\nError handling")
    err, _ = tfs_readByte(fd2)
    print(f"  read deleted file:   err={err} (expected {ERR_BADFD})")
    print(f"  open long name:      err={tfs_open('waytoolong')} (expected {ERR_NAMELONG})")
    print(f"  seek past EOF:       err={tfs_seek(fd1, 99999)} (expected {ERR_SEEKOUT})")
    tfs_seek(fd1, len(new_msg))
    err, _ = tfs_readByte(fd1)
    print(f"  read at EOF:         err={err} (expected {ERR_EOF})")

    print("\nClosing files, unmounting")
    tfs_close(fd1)
    tfs_close(fd3)
    tfs_unmount()
    print("  done")

    print("\nRe-mount to verify persistence")
    tfs_mount("tinyFSDisk")
    _, files = tfs_readdir()
    print(f"  files: {files}")

    fd = tfs_open("renamed1")
    tfs_seek(fd, 0)
    print(f'  renamed1: "{read_file(fd)}"')

    fdb = tfs_open("big")
    tfs_seek(fdb, 0)
    br = read_file(fdb)
    print(f"  big ({len(br)} bytes) matches: {br == big_data}")

    tfs_close(fd)
    tfs_close(fdb)
    tfs_unmount()

    print("Demo Complete!")

if __name__ == "__main__":
    main()
