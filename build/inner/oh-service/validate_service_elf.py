"""Validate the file-backed structure of a staged AArch64 shared library."""

import os
import struct
import sys

ELF_HEADER = struct.Struct("<16sHHIQQQIHHHHHH")
PROGRAM_HEADER = struct.Struct("<IIQQQQQQ")
SECTION_HEADER = struct.Struct("<IIQQQQIIQQ")


def validate(path):
    with open(path, "rb") as elf:
        size = os.fstat(elf.fileno()).st_size
        (ident, kind, machine, version, _, phoff, shoff, _, ehsize, phsize,
         phnum, shsize, shnum, shstrndx) = ELF_HEADER.unpack(elf.read(ELF_HEADER.size))
        if (ident[:7] != b"\x7fELF\x02\x01\x01" or (kind, machine, version) != (3, 183, 1)
                or ehsize != ELF_HEADER.size):
            raise ValueError("expected a little-endian ELF64 AArch64 shared object")

        if (phnum == 0 or phsize != PROGRAM_HEADER.size or phoff < ehsize
                or phoff + phnum * phsize > size):
            raise ValueError("invalid program header table")
        elf.seek(phoff)
        loads = []
        dynamic = []
        limit = 1 << 64
        for _ in range(phnum):
            segment, flags, offset, vaddr, _, filesz, memsz, _ = PROGRAM_HEADER.unpack(elf.read(phsize))
            if filesz and offset + filesz > size:
                raise ValueError("truncated program segment")
            if segment not in (1, 2):
                continue
            if filesz > memsz or vaddr + memsz > limit or offset + filesz > limit:
                raise ValueError("invalid segment range")
            if segment == 1 and filesz and flags & 4:
                loads.append((offset, vaddr, filesz, memsz))
            if segment == 2:
                if filesz < 16 or filesz % 16:
                    raise ValueError("invalid dynamic segment size")
                dynamic.append((offset, vaddr, filesz, memsz))
        if len(dynamic) != 1:
            raise ValueError("expected one file-backed dynamic segment")
        offset, vaddr, filesz, memsz = dynamic[0]
        if not any(
            0 <= offset - load_offset == vaddr - load_addr
            and offset + filesz <= load_offset + load_filesz
            and vaddr + memsz <= load_addr + load_memsz
            for load_offset, load_addr, load_filesz, load_memsz in loads
        ):
            raise ValueError("dynamic segment is outside a compatible load mapping")

        if shoff or shnum or shstrndx:
            if (shnum == 0 or shsize != SECTION_HEADER.size or shoff < ehsize
                    or shstrndx >= shnum or shoff + shnum * shsize > size):
                raise ValueError("invalid section header table")
            elf.seek(shoff)
            for _ in range(shnum):
                _, section, _, _, offset, length, _, _, _, _ = SECTION_HEADER.unpack(elf.read(shsize))
                if section != 8 and length and offset + length > size:
                    raise ValueError("truncated file-backed section")


if __name__ == "__main__":
    try:
        validate(sys.argv[1])
    except (OSError, ValueError, struct.error) as exc:
        sys.exit(f"{sys.argv[1]}: invalid ELF: {exc}")
