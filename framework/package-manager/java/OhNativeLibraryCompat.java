package adapter.packagemanager;

import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * An installed app's native libraries as OH's loader needs them, staged on the device: the rewrites manifest's
 * probe_source_app.py (loader_compat_bytes, libraries_bound_locally) makes on a PC before every launch, in the same
 * order and with the same results (checked byte for byte against it on the downloaded apps' libraries).
 *
 * - DT_ANDROID_RELR{,SZ,ENT} renamed DT_RELR{,SZ,ENT}: OH's musl applies DT_RELR, not Android's tag numbers
 *   (Facebook, Instagram and Messenger died calling an unrelocated INIT_ARRAY entry).
 * - Null and -1 entries dropped from the init and fini arrays: bionic skips them, musl calls them (TikTok).
 * - GLOB_DAT/ABS64 relocations to a GL-named object the library defines bound to it (Rive's loader stored into the
 *   Mali driver's code).
 * - Relocations to the library's own definitions of names the board's global libraries also export bound to the
 *   library's own (ctrip's LZMA SDK called the board's liblzma), for the libraries that do not share such a name
 *   with another of the app's libraries that reaches them (librariesBoundLocally).
 * - DT_INIT_ARRAY{,SZ} renamed when the library also has DT_INIT, so that the bionic shim runs DT_INIT first
 *   (iQIYI's libmsaoaidsec.so); only with a shim that runs renamed arrays.
 */
public final class OhNativeLibraryCompat {
    static final long DT_NEEDED = 1, DT_PLTRELSZ = 2, DT_STRTAB = 5, DT_SYMTAB = 6, DT_RELA = 7, DT_RELASZ = 8,
            DT_RELAENT = 9, DT_INIT = 12, DT_SONAME = 14, DT_PLTREL = 20, DT_JMPREL = 23, DT_INIT_ARRAY = 25,
            DT_FINI_ARRAY = 26, DT_INIT_ARRAYSZ = 27, DT_FINI_ARRAYSZ = 28, DT_RELR = 36;
    static final long WL_DT_INIT_ARRAY = 0x6FFFE0F0L, WL_DT_INIT_ARRAYSZ = 0x6FFFE0F1L;
    static final long R_AARCH64_ABS64 = 257, R_AARCH64_GLOB_DAT = 1025, R_AARCH64_JUMP_SLOT = 1026,
            R_AARCH64_RELATIVE = 1027;
    private static final Map<Long, Long> ANDROID_RELR_TAGS = new HashMap<>();
    private static final Set<Long> ANDROID_PACKED_TAGS = new HashSet<>(
            Arrays.asList(0x6000000FL, 0x60000010L, 0x60000011L, 0x60000012L));
    static {
        ANDROID_RELR_TAGS.put(0x6FFFE000L, 36L);
        ANDROID_RELR_TAGS.put(0x6FFFE001L, 35L);
        ANDROID_RELR_TAGS.put(0x6FFFE003L, 37L);
    }
    private static final Pattern GL_POINTER_NAME = Pattern.compile("^(gl|egl|vk)[A-Z]");
    private static final Pattern RUNTIME_ABI_NAME =
            Pattern.compile("^(__|_Unwind_|_Z(St|T[IS]|nw|na|dl|da)|JNI_On|_ZN7_(JNIEnv|JavaVM))");
    private static final Pattern EXECUTABLE_SKIPPED = Pattern.compile("^(JNI_On|_ZN7_(JNIEnv|JavaVM))|_init$|_fini$");

    /** The names global libraries in an app's process export (board + runtime, and the executable's). */
    public static final class BoardExports {
        final Set<String> names = new HashSet<>();

        public BoardExports(Collection<String> board, Collection<String> executable) {
            for (String n : board) if (!RUNTIME_ABI_NAME.matcher(n).find()) names.add(n);
            if (executable != null) for (String n : executable) if (!EXECUTABLE_SKIPPED.matcher(n).find()) names.add(n);
        }
    }

    private OhNativeLibraryCompat() {}

    // --- little-endian access ---
    static long u64(byte[] d, int at) {
        long v = 0;
        for (int i = 7; i >= 0; i--) v = (v << 8) | (d[at + i] & 0xFF);
        return v;
    }

    static int u32(byte[] d, int at) {
        return (d[at] & 0xFF) | (d[at + 1] & 0xFF) << 8 | (d[at + 2] & 0xFF) << 16 | (d[at + 3] & 0xFF) << 24;
    }

    static int u16(byte[] d, int at) {
        return (d[at] & 0xFF) | (d[at + 1] & 0xFF) << 8;
    }

    static void put64(byte[] d, int at, long v) {
        for (int i = 0; i < 8; i++) { d[at + i] = (byte) v; v >>>= 8; }
    }

    static boolean elf64le(byte[] d) {
        return d.length >= 64 && d[0] == 0x7F && d[1] == 'E' && d[2] == 'L' && d[3] == 'F' && d[4] == 2 && d[5] == 1;
    }

    /** PT_LOAD segments (vaddr, offset, filesz) and PT_DYNAMIC (offset, size). */
    private static final class Segments {
        final List<long[]> loads = new ArrayList<>();
        long[] dynamic;

        Segments(byte[] d) {
            int phoff = (int) u64(d, 0x20), count = u16(d, 0x38);
            for (int i = 0; i < count; i++) {
                int h = phoff + i * 56;
                int kind = u32(d, h);
                if (kind == 1) loads.add(new long[] {u64(d, h + 16), u64(d, h + 8), u64(d, h + 32)});
                else if (kind == 2) dynamic = new long[] {u64(d, h + 8), u64(d, h + 32)};
            }
        }

        Long offsetOf(long vaddr) {
            for (long[] l : loads) if (Long.compareUnsigned(l[0], vaddr) <= 0 && Long.compareUnsigned(vaddr, l[0] + l[2]) < 0) {
                return l[1] + vaddr - l[0];
            }
            return null;
        }
    }

    /** First occurrence of each dynamic tag before DT_NULL: tag -> {entry position, value}. */
    private static Map<Long, long[]> tags(byte[] d, long[] dynamic) {
        Map<Long, long[]> tags = new LinkedHashMap<>();
        for (long p = dynamic[0]; p < dynamic[0] + dynamic[1]; p += 16) {
            long tag = u64(d, (int) p);
            if (tag == 0) break;
            tags.putIfAbsent(tag, new long[] {p, u64(d, (int) p + 8)});
        }
        return tags;
    }

    private static boolean packed(Map<Long, long[]> tags) {
        for (long t : ANDROID_PACKED_TAGS) if (tags.containsKey(t)) return true;
        return false;
    }

    /** DT_ANDROID_RELR* -> DT_RELR*; null when the library has none (or DT_RELR already). */
    static byte[] androidRelrRetagged(byte[] in) {
        if (!elf64le(in)) return null;
        byte[] d = in.clone();
        int phoff = (int) u64(d, 0x20), count = u16(d, 0x38);
        boolean changed = false;
        for (int i = 0; i < count; i++) {
            int h = phoff + i * 56;
            if (u32(d, h) != 2) continue;
            int offset = (int) u64(d, h + 8);
            long size = u64(d, h + 32);
            for (long p = 0; p < size; p += 16) if (u64(d, (int) (offset + p)) == DT_RELR) return null;
            for (long p = 0; p < size; p += 16) {
                long tag = u64(d, (int) (offset + p));
                if (tag == 0) break;
                Long to = ANDROID_RELR_TAGS.get(tag);
                if (to != null) { put64(d, (int) (offset + p), to); changed = true; }
            }
        }
        return changed ? d : null;
    }

    /** Null and -1 entries dropped from the init and fini arrays; null when there are none. */
    static byte[] initArraySanitized(byte[] in) {
        if (!elf64le(in)) return null;
        byte[] d = in.clone();
        Segments s = new Segments(d);
        if (s.dynamic == null) return null;
        Map<Long, long[]> tags = tags(d, s.dynamic);
        if (packed(tags)) return null;
        List<Long> relocations = new ArrayList<>();
        if (tags.containsKey(DT_RELA) && tags.containsKey(DT_RELASZ)) {
            Long start = s.offsetOf(tags.get(DT_RELA)[1]);
            long size = tags.get(DT_RELASZ)[1];
            long entry = tags.containsKey(DT_RELAENT) ? tags.get(DT_RELAENT)[1] : 24;
            if (start != null && entry != 0) for (long r = start; r < start + size; r += entry) relocations.add(r);
        }
        boolean changed = false;
        for (long[] pair : new long[][] {{DT_INIT_ARRAY, DT_INIT_ARRAYSZ}, {DT_FINI_ARRAY, DT_FINI_ARRAYSZ}}) {
            if (!tags.containsKey(pair[0]) || !tags.containsKey(pair[1])) continue;
            long base = tags.get(pair[0])[1];
            int slots = (int) (tags.get(pair[1])[1] / 8);
            Long startL = s.offsetOf(base);
            if (startL == null || slots == 0) continue;
            int start = (int) (long) startL;
            Map<Integer, Long> relocated = new HashMap<>();
            for (long entry : relocations) {
                long target = u64(d, (int) entry);
                if (Long.compareUnsigned(base, target) <= 0 && Long.compareUnsigned(target, base + slots * 8L) < 0
                        && (target - base) % 8 == 0) {
                    relocated.put((int) ((target - base) / 8), entry);
                }
            }
            long[] values = new long[slots];
            for (int i = 0; i < slots; i++) values[i] = u64(d, start + 8 * i);
            List<Integer> kept = new ArrayList<>();
            for (int i = 0; i < slots; i++) if (relocated.containsKey(i) || (values[i] != 0 && values[i] != -1L)) kept.add(i);
            if (kept.size() == slots) continue;
            boolean immovable = false;
            for (int n = 0; n < kept.size(); n++) if (n != kept.get(n) && !relocated.containsKey(kept.get(n))) immovable = true;
            if (immovable) {
                int max = kept.isEmpty() ? -1 : kept.get(kept.size() - 1);
                kept = new ArrayList<>();
                for (int i = 0; i <= max; i++) kept.add(i);
                if (kept.size() == slots) continue;
            }
            for (int n = 0; n < kept.size(); n++) {
                int old = kept.get(n);
                if (n == old) continue;
                put64(d, start + 8 * n, values[old]);
                Long r = relocated.get(old);
                if (r != null) put64(d, (int) (long) r, base + 8L * n);
            }
            for (int slot = kept.size(); slot < slots; slot++) put64(d, start + 8 * slot, 0);
            put64(d, (int) tags.get(pair[1])[0] + 8, 8L * kept.size());
            changed = true;
        }
        return changed ? d : null;
    }

    /** DT_INIT_ARRAY{,SZ} renamed when DT_INIT is present too; null otherwise. */
    static byte[] legacyInitStaged(byte[] in) {
        if (!elf64le(in)) return null;
        byte[] d = in.clone();
        int phoff = (int) u64(d, 0x20), count = u16(d, 0x38);
        long[] dynamic = null;
        for (int i = 0; i < count; i++) {
            int h = phoff + i * 56;
            if (u32(d, h) == 2) dynamic = new long[] {u64(d, h + 8), u64(d, h + 32)};
        }
        if (dynamic == null) return null;
        Map<Long, long[]> tags = tags(d, dynamic);
        if (!tags.containsKey(DT_INIT) || !tags.containsKey(DT_INIT_ARRAY) || !tags.containsKey(DT_INIT_ARRAYSZ)) return null;
        if (u64(d, (int) tags.get(DT_INIT_ARRAYSZ)[0] + 8) == 0 || tags.containsKey(WL_DT_INIT_ARRAY)) return null;
        put64(d, (int) tags.get(DT_INIT_ARRAY)[0], WL_DT_INIT_ARRAY);
        put64(d, (int) tags.get(DT_INIT_ARRAYSZ)[0], WL_DT_INIT_ARRAYSZ);
        return d;
    }

    private static String cString(byte[] d, int at) {
        int end = at;
        while (d[end] != 0) end++;
        return new String(d, at, end - at, StandardCharsets.ISO_8859_1);
    }

    /** GLOB_DAT/ABS64 to a GL-named object the library defines -> RELATIVE to it; null when none. */
    static byte[] glPointersBoundLocally(byte[] in) {
        if (!elf64le(in)) return null;
        byte[] d = in.clone();
        Segments s = new Segments(d);
        if (s.dynamic == null) return null;
        Map<Long, long[]> tags = tags(d, s.dynamic);
        if (packed(tags) || !tags.containsKey(DT_RELA) || !tags.containsKey(DT_RELASZ)
                || !tags.containsKey(DT_SYMTAB) || !tags.containsKey(DT_STRTAB)) return null;
        Long start = s.offsetOf(tags.get(DT_RELA)[1]), symtab = s.offsetOf(tags.get(DT_SYMTAB)[1]),
                strtab = s.offsetOf(tags.get(DT_STRTAB)[1]);
        long entry = tags.containsKey(DT_RELAENT) ? tags.get(DT_RELAENT)[1] : 24;
        if (start == null || symtab == null || strtab == null || entry == 0) return null;
        boolean changed = false;
        for (long r = start; r < start + tags.get(DT_RELASZ)[1]; r += entry) {
            int rela = (int) r;
            long info = u64(d, rela + 8);
            long type = info & 0xFFFFFFFFL;
            if (type != R_AARCH64_ABS64 && type != R_AARCH64_GLOB_DAT) continue;
            int sym = (int) (symtab + (info >>> 32) * 24);
            int nameAt = (int) (strtab + (u32(d, sym) & 0xFFFFFFFFL));
            int kind = d[sym + 4] & 0xF, section = u16(d, sym + 6);
            long value = u64(d, sym + 8);
            String prefix = new String(d, nameAt, Math.min(4, d.length - nameAt), StandardCharsets.ISO_8859_1);
            if (kind != 1 || section == 0 || !GL_POINTER_NAME.matcher(prefix).find()) continue;
            long addend = u64(d, rela + 16);
            put64(d, rela + 8, R_AARCH64_RELATIVE);
            put64(d, rela + 16, value + addend);
            changed = true;
        }
        return changed ? d : null;
    }

    /** JUMP_SLOT/GLOB_DAT/ABS64 to an own definition of a board-exported name -> RELATIVE; null when none. */
    static byte[] ownExportsBoundLocally(byte[] in, BoardExports board) {
        try {
            return ownExports(in, board);
        } catch (RuntimeException e) {   // a malformed dynamic section: left to the loader as it is
            return null;
        }
    }

    private static byte[] ownExports(byte[] in, BoardExports board) {
        if (board == null || board.names.isEmpty() || !elf64le(in)) return null;
        byte[] d = in.clone();
        Segments s = new Segments(d);
        if (s.dynamic == null) return null;
        Map<Long, long[]> tags = tags(d, s.dynamic);
        if (!tags.containsKey(DT_SYMTAB) || !tags.containsKey(DT_STRTAB)) return null;
        Long symtab = s.offsetOf(tags.get(DT_SYMTAB)[1]), strtab = s.offsetOf(tags.get(DT_STRTAB)[1]);
        if (symtab == null || strtab == null) return null;
        List<long[]> tables = new ArrayList<>();   // {start or -1, size, entry}
        if (tags.containsKey(DT_RELA) && tags.containsKey(DT_RELASZ) && !packed(tags)) {
            Long st = s.offsetOf(tags.get(DT_RELA)[1]);
            tables.add(new long[] {st == null ? -1 : st, tags.get(DT_RELASZ)[1],
                    tags.containsKey(DT_RELAENT) ? tags.get(DT_RELAENT)[1] : 24});
        }
        long pltrel = tags.containsKey(DT_PLTREL) ? tags.get(DT_PLTREL)[1] : DT_RELA;
        if (tags.containsKey(DT_JMPREL) && tags.containsKey(DT_PLTRELSZ) && pltrel == DT_RELA) {
            Long st = s.offsetOf(tags.get(DT_JMPREL)[1]);
            tables.add(new long[] {st == null ? -1 : st, tags.get(DT_PLTRELSZ)[1], 24});
        }
        Map<Long, Long> local = new HashMap<>();   // symbol index -> value, or absent-marker NONE
        final Long none = Long.MIN_VALUE + 7;
        boolean changed = false;
        for (long[] t : tables) {
            if (t[0] < 0 || t[2] == 0) continue;
            for (long r = t[0]; r < t[0] + t[1]; r += t[2]) {
                int rela = (int) r;
                long info = u64(d, rela + 8);
                long type = info & 0xFFFFFFFFL;
                if (type != R_AARCH64_ABS64 && type != R_AARCH64_GLOB_DAT && type != R_AARCH64_JUMP_SLOT) continue;
                long index = info >>> 32;
                if (!local.containsKey(index)) {
                    int sym = (int) (symtab + index * 24);
                    String name = cString(d, (int) (strtab + (u32(d, sym) & 0xFFFFFFFFL)));
                    int kind = d[sym + 4] & 0xF, bind = (d[sym + 4] & 0xFF) >> 4;
                    int visibility = d[sym + 5] & 3, section = u16(d, sym + 6);
                    boolean own = (kind == 1 || kind == 2) && (bind == 1 || bind == 2) && visibility == 0 && section != 0
                            && board.names.contains(name);
                    local.put(index, own ? u64(d, sym + 8) : none);
                }
                Long value = local.get(index);
                if (value.equals(none)) continue;
                long addend = u64(d, rela + 16);
                put64(d, rela + 8, R_AARCH64_RELATIVE);
                put64(d, rela + 16, value + addend);
                changed = true;
            }
        }
        return changed ? d : null;
    }

    // --- which libraries the own-exports rewrite applies to (libraries_bound_locally) ---

    /** {defined, imported} dynamic symbol names from the section headers; empty sets for unusable ones. */
    static Set<String>[] dynamicSymbolNames(byte[] d) {
        @SuppressWarnings("unchecked") Set<String>[] out = new Set[] {new HashSet<String>(), new HashSet<String>()};
        try {
            if (!elf64le(d)) return out;
            long shoff = u64(d, 0x28);
            int size = u16(d, 0x3a), count = u16(d, 0x3c);
            for (int i = 0; i < count; i++) {
                long header = shoff + (long) i * size;
                if (header + 64 > d.length || u32(d, (int) header + 4) != 11) continue;
                long link = shoff + (u32(d, (int) header + 40) & 0xFFFFFFFFL) * size;
                long strtab = u64(d, (int) link + 24), symtab = u64(d, (int) header + 24), symsize = u64(d, (int) header + 32);
                for (long sym = symtab + 24; sym < symtab + symsize; sym += 24) {
                    String name = cString(d, (int) (strtab + (u32(d, (int) sym) & 0xFFFFFFFFL)));
                    int bind = (d[(int) sym + 4] & 0xFF) >> 4;
                    if ((bind == 1 || bind == 2) && !name.isEmpty()) {
                        (u16(d, (int) sym + 6) == 0 ? out[1] : out[0]).add(name);
                    }
                }
            }
        } catch (RuntimeException e) {
            out[0].clear();
            out[1].clear();
        }
        return out;
    }

    /** {soname or null, needed names} from the section headers, or null when unusable. */
    static Object[] dynamicNeeded(byte[] d) {
        try {
            if (!elf64le(d)) return null;
            long shoff = u64(d, 0x28);
            int size = u16(d, 0x3a), count = u16(d, 0x3c);
            for (int i = 0; i < count; i++) {
                long header = shoff + (long) i * size;
                if (header + 64 > d.length || u32(d, (int) header + 4) != 6) continue;
                long link = shoff + (u32(d, (int) header + 40) & 0xFFFFFFFFL) * size;
                long strtab = u64(d, (int) link + 24), dyn = u64(d, (int) header + 24), dynsize = u64(d, (int) header + 32);
                String soname = null;
                Set<String> needed = new HashSet<>();
                for (long e = dyn; e < dyn + dynsize; e += 16) {
                    long tag = u64(d, (int) e), value = u64(d, (int) e + 8);
                    if (tag == 0) break;
                    if (tag == DT_NEEDED || tag == DT_SONAME) {
                        String name = cString(d, (int) (strtab + value));
                        if (tag == DT_NEEDED) needed.add(name); else soname = name;
                    }
                }
                return new Object[] {soname, needed};
            }
            return null;
        } catch (RuntimeException e) {
            return null;
        }
    }

    /** The libraries ownExportsBoundLocally may change (see the class comment). */
    @SuppressWarnings("unchecked")
    public static Set<String> librariesBoundLocally(Map<String, byte[]> libraries, BoardExports board) {
        Set<String> boardNames = board == null ? new HashSet<>() : board.names;
        Map<String, Set<String>[]> symbols = new HashMap<>();
        Map<String, Set<String>> links = new HashMap<>();
        Map<String, String> byName = new HashMap<>();
        for (Map.Entry<String, byte[]> e : libraries.entrySet()) {
            symbols.put(e.getKey(), dynamicSymbolNames(e.getValue()));
            Object[] dyn = dynamicNeeded(e.getValue());
            links.put(e.getKey(), dyn == null ? null : (Set<String>) dyn[1]);
            byName.put(e.getKey(), e.getKey());
            if (dyn != null && dyn[0] != null) byName.putIfAbsent((String) dyn[0], e.getKey());
        }
        Map<String, Set<String>> reach = new HashMap<>();
        for (String library : libraries.keySet()) {
            Set<String> seen = new HashSet<>();
            Deque<String> todo = new ArrayDeque<>();
            todo.push(library);
            while (!todo.isEmpty()) {
                String current = todo.pop();
                Set<String> needed = links.get(current);
                Set<String> targets = new HashSet<>();
                if (needed == null) targets.addAll(libraries.keySet());
                else for (String n : needed) if (byName.containsKey(n)) targets.add(byName.get(n));
                for (String t : targets) {
                    if (seen.contains(t) || t.equals(library)) continue;
                    seen.add(t);
                    todo.push(t);
                }
            }
            reach.put(library, seen);
        }
        Set<String> chosen = new HashSet<>();
        for (String library : libraries.keySet()) {
            Set<String> defined = symbols.get(library)[0], imported = symbols.get(library)[1];
            Set<String> own = new HashSet<>(defined);
            own.retainAll(boardNames);
            boolean shared = false;
            for (String other : libraries.keySet()) {
                if (other.equals(library)) continue;
                if (reach.get(other).contains(library)) {
                    for (String n : own) if (symbols.get(other)[1].contains(n)) { shared = true; break; }
                }
                if (!shared && reach.get(library).contains(other)) {
                    for (String n : imported) {
                        if (boardNames.contains(n) && symbols.get(other)[0].contains(n)) { shared = true; break; }
                    }
                }
                if (shared) break;
            }
            if (!shared) chosen.add(library);
        }
        return chosen;
    }

    /** loader_compat_bytes: the library as the loader needs it, or null when it needs no change. */
    public static byte[] compat(byte[] original, boolean bindOwn, boolean legacyInit, BoardExports board) {
        byte[] retagged = androidRelrRetagged(original);
        byte[] sanitized = initArraySanitized(retagged != null ? retagged : original);
        byte[] bound = glPointersBoundLocally(first(sanitized, retagged, original));
        byte[] own = bindOwn ? ownExportsBoundLocally(first(bound, sanitized, retagged, original), board) : null;
        byte[] legacy = legacyInit ? legacyInitStaged(first(own, bound, sanitized, retagged, original)) : null;
        return first(legacy, own, bound, sanitized, retagged);
    }

    private static byte[] first(byte[]... options) {
        for (byte[] o : options) if (o != null) return o;
        return null;
    }

    // A check against probe_source_app.py: java ... OhNativeLibraryCompat <board-exports> <exe-exports> <legacy 0|1> <lib.so>...
    // prints "<name> <sha256 of the result or 'unchanged'> <bound-locally 0|1>" per library.
    public static void main(String[] args) throws Exception {
        BoardExports board = new BoardExports(words(args[0]), words(args[1]));
        boolean legacy = args[2].equals("1");
        Map<String, byte[]> libs = new LinkedHashMap<>();
        for (int i = 3; i < args.length; i++) {
            java.nio.file.Path p = java.nio.file.Paths.get(args[i]);
            libs.put(p.getFileName().toString(), java.nio.file.Files.readAllBytes(p));
        }
        Set<String> local = librariesBoundLocally(libs, board);
        java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
        for (Map.Entry<String, byte[]> e : libs.entrySet()) {
            byte[] out = compat(e.getValue(), local.contains(e.getKey()), legacy, board);
            String h = out == null ? "unchanged" : String.format("%064x", new java.math.BigInteger(1, md.digest(out)));
            System.out.println(e.getKey() + " " + h + " " + (local.contains(e.getKey()) ? 1 : 0));
        }
    }

    private static List<String> words(String path) throws Exception {
        if (path.equals("-")) return new ArrayList<>();
        return Arrays.asList(new String(java.nio.file.Files.readAllBytes(java.nio.file.Paths.get(path)),
                StandardCharsets.ISO_8859_1).split("\\s+"));
    }
}
