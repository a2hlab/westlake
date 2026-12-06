#!/usr/bin/env python3
"""Minimal real AArch64 ELF64 LE ET_DYN fixtures and a GNU-readelf-style printer for them.

make_elf() builds: ELF header (e_machine 183), program headers PT_LOAD (whole file) +
PT_DYNAMIC, sections .dynstr / .dynamic (same offset and size as PT_DYNAMIC) / .shstrtab,
DT_NEEDED entries + DT_STRTAB + DT_STRSZ + DT_NULL.  Variants damage one property.
make_interp_elf() builds the head of a dynamically linked executable (PT_LOAD + PT_INTERP, the interp path).

As a command it stands in for the build host's GNU readelf on these files (no readelf on
the Mac nodes):  elf_fixture.py readelf -lW|-SW|-dW|-d FILE   and   elf_fixture.py is-elf FILE.
The -d rule follows binutils readelf.c (process_program_headers): the table is read at
the .dynamic SECTION's offset/size when section headers name one, else at PT_DYNAMIC;
a table outside the file is an error (exit 1).  Output layout is GNU's -W layout.
"""
import struct
import sys

PT_LOAD, PT_DYNAMIC = 1, 2
SHT_STRTAB, SHT_DYNAMIC = 3, 6
DT_NULL, DT_NEEDED, DT_STRTAB, DT_STRSZ = 0, 1, 5, 10
DYNSTR_OFF, DYNAMIC_OFF = 0x100, 0x200
BIAS = 0x10000          # load bias: p_vaddr = p_offset + BIAS, so vaddr and file-offset checks differ
VARIANTS = ("valid", "segment-disagrees", "section-only", "segment-past-eof", "truncated", "static",
            "vaddr-unmapped", "strtab-unmapped", "strtab-moved", "no-sections", "dynamic-in-bss")


def make_elf(needed=("libc.so",), variant="valid", marker=""):
    assert variant in VARIANTS, variant
    dynamic = variant != "static"
    no_sections = variant == "no-sections"
    dynstr = b"\0" + b"".join(n.encode() + b"\0" for n in needed) + (marker.encode() + b"\0" if marker else b"")
    moved = b"\0libforbidden.so\0"           # a 2nd string table, for strtab-moved
    # Dynamic array.  DT_STRTAB is a VADDR (file offset + BIAS); DT_NEEDED offsets
    # are relative to whatever string table DT_STRTAB names -- GNU readelf (and the
    # loader) resolve names through it, not through the .dynstr section.
    entries, pos = [], 1
    for n in needed:
        entries.append((DT_NEEDED, pos))
        pos += len(n) + 1
    n_entries = (1 if variant == "strtab-moved" else len(needed)) + 3   # NEEDED(s) + STRTAB + STRSZ + NULL
    moved_off = DYNAMIC_OFF + 16 * n_entries                            # the moved table sits after the array
    if variant == "strtab-moved":
        entries = [(DT_NEEDED, 1)]                                      # offset 1 in moved = "libforbidden.so"
        strtab_val, strsz = moved_off + BIAS, len(moved)
    elif variant == "strtab-unmapped":
        strtab_val, strsz = DYNSTR_OFF + BIAS + 0x40000000, len(dynstr)   # a vaddr in no PT_LOAD
    else:
        strtab_val, strsz = DYNSTR_OFF + BIAS, len(dynstr)
    entries += [(DT_STRTAB, strtab_val), (DT_STRSZ, strsz), (DT_NULL, 0)]
    table = b"".join(struct.pack("<qQ", t, v) for t, v in entries)
    assert len(table) == 16 * n_entries, (len(table), n_entries)
    shstr = b"\0.dynstr\0.dynamic\0.shstrtab\0"
    names = {".dynstr": 1, ".dynamic": 9, ".shstrtab": 18}
    image = bytearray(DYNAMIC_OFF)
    if dynamic:
        image[DYNSTR_OFF:DYNSTR_OFF + len(dynstr)] = dynstr
        image += table
        if variant == "strtab-moved":
            assert len(image) == moved_off, (len(image), moved_off)
            image += moved
    image += b"\0" * 16                     # gap: a segment moved by 16 bytes stays inside the file
    shstr_off = len(image)
    image += shstr
    while len(image) % 8:
        image += b"\0"
    sh_off = len(image)
    sections = [struct.pack("<IIQQQQIIQQ", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)]
    if dynamic:
        sections.append(struct.pack("<IIQQQQIIQQ", names[".dynstr"], SHT_STRTAB, 2, DYNSTR_OFF + BIAS, DYNSTR_OFF,
                                    len(dynstr), 0, 0, 1, 0))
        sections.append(struct.pack("<IIQQQQIIQQ", names[".dynamic"], SHT_DYNAMIC, 3, DYNAMIC_OFF + BIAS, DYNAMIC_OFF,
                                    len(table), 1, 0, 8, 16))
    sections.append(struct.pack("<IIQQQQIIQQ", names[".shstrtab"], SHT_STRTAB, 0, 0, shstr_off,
                                len(shstr), 0, 0, 1, 0))
    if not no_sections:
        image += b"".join(sections)
    size = len(image)
    # dynamic-in-bss: the PT_LOAD's file-backed part ends where .dynamic starts; the
    # table is only in its zero-filled (memsz) tail at run time
    load_filesz = DYNAMIC_OFF if variant == "dynamic-in-bss" else size
    phdrs = [struct.pack("<IIQQQQQQ", PT_LOAD, 6, 0, BIAS, BIAS, load_filesz, size, 0x1000)]
    if dynamic and variant != "section-only":
        seg_off = DYNAMIC_OFF
        if variant == "segment-disagrees":
            seg_off = DYNAMIC_OFF + 16      # the loader reads 16 bytes further on
        if variant == "segment-past-eof":
            seg_off = size - 16             # 16 of len(table) bytes are in the file
        seg_vaddr = seg_off + BIAS
        if variant == "vaddr-unmapped":
            seg_vaddr = seg_off + BIAS + 0x40000000   # a p_vaddr in no PT_LOAD
        phdrs.append(struct.pack("<IIQQQQQQ", PT_DYNAMIC, 6, seg_off, seg_vaddr, seg_vaddr, len(table), len(table), 8))
    image[64:64 + 56 * len(phdrs)] = b"".join(phdrs)
    struct.pack_into("<16sHHIQQQIHHHHHH", image, 0, b"\x7fELF\x02\x01\x01" + b"\0" * 9, 3, 183, 1, 0, 64,
                     0 if no_sections else sh_off, 0, 64, 56, len(phdrs), 64,
                     0 if no_sections else len(sections), 0 if no_sections else len(sections) - 1)
    if variant == "truncated":
        image = image[:DYNAMIC_OFF + 8]     # cut inside the first dynamic entry
    return bytes(image)


PT_INTERP = 3


def make_interp_elf(interp="/system/android/bin/linker64"):
    """a dynamically linked executable's head as the board's zygote-class probe reads it (deploy_all_init zboard_class,
    deploy_update zset_plan, deploy_board D3): ELF header, PT_LOAD then PT_INTERP (not the first header), the interp
    path with its NUL"""
    path = interp.encode() + b"\0"
    off = 64 + 2 * 56
    size = off + len(path)
    image = bytearray(size)
    struct.pack_into("<16sHHIQQQIHHHHHH", image, 0, b"\x7fELF\x02\x01\x01" + b"\0" * 9, 3, 183, 1, 0, 64, 0, 0, 64, 56,
                     2, 64, 0, 0)
    image[64:off] = (struct.pack("<IIQQQQQQ", PT_LOAD, 5, 0, BIAS, BIAS, size, size, 0x1000)
                     + struct.pack("<IIQQQQQQ", PT_INTERP, 4, off, off + BIAS, off + BIAS, len(path), len(path), 1))
    image[off:] = path
    return bytes(image)


def make_static_elf():
    """a statically linked executable's head (the B′ launcher's shape) as the zygote-class probe reads it: ELF header and
    one PT_LOAD over the whole file, no PT_INTERP -- a fully read ELF64 LE without PT_INTERP, DYN=0"""
    size = 64 + 56 + 64
    image = bytearray(size)
    struct.pack_into("<16sHHIQQQIHHHHHH", image, 0, b"\x7fELF\x02\x01\x01" + b"\0" * 9, 2, 183, 1, BIAS, 64, 0, 0, 64, 56,
                     1, 64, 0, 0)
    image[64:120] = struct.pack("<IIQQQQQQ", PT_LOAD, 5, 0, BIAS, BIAS, size, size, 0x1000)
    return bytes(image)


def _parse(data):
    if data[:6] != b"\x7fELF\x02\x01" or len(data) < 64:
        raise SystemExit("readelf: Error: Not an ELF file - it has the wrong magic bytes at the start")
    (_, etype, mach, _, _, phoff, shoff, _, _, phentsz, phnum, shentsz, shnum, shstrndx) = \
        struct.unpack_from("<16sHHIQQQIHHHHHH", data, 0)
    phdrs = []
    if phoff + phnum * phentsz <= len(data):
        for i in range(phnum):
            phdrs.append(struct.unpack_from("<IIQQQQQQ", data, phoff + i * phentsz))
    else:
        phdrs = None
    shdrs = None
    if shnum and shoff + shnum * shentsz <= len(data):
        raw = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsz) for i in range(shnum)]
        strtab = raw[shstrndx] if shstrndx < shnum else None

        def name(off):
            if not strtab or strtab[4] + off >= len(data):
                return ""
            start = strtab[4] + off
            return data[start:data.index(b"\0", start)].decode()
        shdrs = [(name(s[0]),) + s for s in raw]
    elif not shnum:
        shdrs = []
    return phdrs, shdrs


def readelf(option, path):
    data = open(path, "rb").read()
    phdrs, shdrs = _parse(data)
    out = []
    if option.startswith("-l"):
        if phdrs is None:
            print("readelf: Error: Reading program headers extends past end of file", file=sys.stderr)
            return 1
        out += ["", "Elf file type is DYN (Shared object file)", "Entry point 0x0",
                f"There are {len(phdrs)} program headers, starting at offset 64", "", "Program Headers:",
                "  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align"]
        for kind, flags, off, vaddr, paddr, filesz, memsz, align in phdrs:
            label = {PT_LOAD: "LOAD", PT_DYNAMIC: "DYNAMIC"}.get(kind, f"LOPROC+{kind:#x}" if kind else "NULL")
            fl = ("R" if flags & 4 else " ") + ("W" if flags & 2 else " ") + ("E" if flags & 1 else " ")
            out.append(f"  {label:<14} 0x{off:06x} 0x{vaddr:016x} 0x{paddr:016x} 0x{filesz:06x} 0x{memsz:06x} {fl} 0x{align:x}")
    elif option.startswith("-S"):
        if shdrs is None:
            print("readelf: Error: Reading section headers extends past end of file", file=sys.stderr)
            return 1
        out += [f"There are {len(shdrs)} section headers:", "", "Section Headers:",
                "  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al"]
        for i, (nm, _, kind, flags, addr, off, size, link, info, align, entsz) in enumerate(shdrs):
            label = {0: "NULL", SHT_STRTAB: "STRTAB", SHT_DYNAMIC: "DYNAMIC"}.get(kind, "PROGBITS")
            fl = ("W" if flags & 1 else "") + ("A" if flags & 2 else "")
            out.append(f"  [{i:2}] {nm:<17.17} {label:<15} {addr:016x} {off:06x} {size:06x} {entsz:02x} {fl:>3} {link:2} {info:3} {align:2}")
    elif option.startswith("-d"):
        seg = [p for p in (phdrs or []) if p[0] == PT_DYNAMIC]
        sec = [s for s in (shdrs or []) if s[0] == ".dynamic"]
        if not seg:
            print("\nThere is no dynamic section in this file.")
            return 0
        off, size = seg[0][2], seg[0][5]
        if sec:
            s_off, s_size = sec[0][5], sec[0][6]
            if s_off < off or s_off + s_size > off + size:
                print("readelf: Warning: the .dynamic section is not contained within the dynamic segment", file=sys.stderr)
            elif s_off != off:
                print("readelf: Warning: the .dynamic section is not the same as the dynamic segment", file=sys.stderr)
            off, size = s_off, s_size
        if off > len(data) or size > len(data) - off:
            print("readelf: Error: the dynamic segment offset + size exceeds the size of the file", file=sys.stderr)
            print("readelf: Error: Unable to read in dynamic data", file=sys.stderr)
            return 1
        rows = []
        for pos in range(off, off + size - size % 16, 16):
            rows.append(struct.unpack_from("<qQ", data, pos))
            if rows[-1][0] == DT_NULL:
                break
        strtab = next((v for t, v in rows if t == DT_STRTAB), None)
        # Names: GNU readelf (2.42, checked on x86 against these fixtures) reads them
        # from the string table SECTION linked by .dynamic's sh_link (.dynstr) when
        # section headers exist; only without sections does it translate DT_STRTAB
        # through the PT_LOAD that maps it (offset_from_vma).
        str_off = None
        if sec and sec[0][7] < len(shdrs or []) and shdrs[sec[0][7]][2] == SHT_STRTAB:
            str_off = shdrs[sec[0][7]][5]
        elif strtab is not None:
            for p in (phdrs or []):
                if p[0] == PT_LOAD and p[3] <= strtab < p[3] + p[6]:   # p_vaddr <= strtab < p_vaddr + p_memsz
                    str_off = strtab - (p[3] - p[2])                   # vaddr - (p_vaddr - p_offset)
                    break
        out += ["", f"Dynamic section at offset {off:#x} contains {len(rows)} entr{'y' if len(rows) == 1 else 'ies'}:",
                "  Tag        Type                         Name/Value"]
        for tag, val in rows:
            if tag == DT_NEEDED and str_off is not None and 0 <= str_off + val < len(data) \
                    and b"\0" in data[str_off + val:]:
                s = data[str_off + val:data.index(b"\0", str_off + val)].decode()
                out.append(f" 0x{tag:016x} (NEEDED)             Shared library: [{s}]")
            elif tag == DT_NEEDED:
                out.append(f" 0x{tag:016x} (NEEDED)             Shared library: [<corrupt string table index>]")
            elif tag == DT_STRTAB:
                out.append(f" 0x{tag:016x} (STRTAB)             {val:#x}")
            elif tag == DT_STRSZ:
                out.append(f" 0x{tag:016x} (STRSZ)              {val} (bytes)")
            elif tag == DT_NULL:
                out.append(f" 0x{tag:016x} (NULL)               0x0")
            else:
                out.append(f" 0x{tag & 0xffffffffffffffff:016x} (<unknown>)          {val:#x}")
    else:
        print(f"elf_fixture: unsupported readelf option {option}", file=sys.stderr)
        return 2
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "is-elf":
        try:
            sys.exit(0 if open(sys.argv[2], "rb").read(4) == b"\x7fELF" else 1)
        except OSError:
            sys.exit(1)
    if sys.argv[1] == "readelf":
        sys.exit(readelf(sys.argv[2], sys.argv[3]))
    if sys.argv[1] == "write":
        open(sys.argv[3], "wb").write(make_elf(sys.argv[4:] or ("libc.so",), sys.argv[2]))
        sys.exit(0)
    sys.exit("usage: elf_fixture.py is-elf FILE | readelf OPT FILE | write VARIANT OUT [NEEDED...]")
