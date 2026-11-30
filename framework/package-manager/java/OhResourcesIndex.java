package adapter.packagemanager;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * Writes an OH resources.index for an installed app's managed bundle on the device, as OH's restool writes it for
 * resources with no qualifiers (the base directory): the app's name, its launcher icon and the host's pages profile.
 *
 * The phones' managed bundles kept the Westlake host's one string, so every app showed on the home screen as
 * "Westlake IME"; the PC made each bundle its own index with restool, which the device does not have. The format,
 * read from restool 6.1.0.003's output (little-endian throughout):
 * <pre>
 *   header   128 bytes: the tool's version string, zero padded
 *            u32 file size, u32 key-set count (1)
 *   KEYS     "KEYS", u32 offset of the id table, u32 key-parameter count (0 for base)
 *   IDSS     "IDSS", u32 resource count, then per resource: u32 id, u32 offset of its record
 *   record   u32 record size, u32 type, u32 id, u16 value length + value + NUL, u16 name length + name + NUL
 *            (lengths count the NUL). A media or profile value is the file's path in the bundle under the module.
 * </pre>
 * Ids run from 0x01000000 in the order the resources are added; restool numbers string, then media, then profile.
 */
public final class OhResourcesIndex {
    public static final int TYPE_STRING = 9;
    public static final int TYPE_MEDIA = 19;
    public static final int TYPE_PROFILE = 20;
    static final String VERSION = "Restool 6.1.0.003";
    static final int FIRST_ID = 0x01000000;

    private static final class Resource {
        final int type;
        final String name;
        final String value;

        Resource(int type, String name, String value) {
            this.type = type;
            this.name = name;
            this.value = value;
        }
    }

    private final List<Resource> resources = new ArrayList<>();

    /** Adds a resource and returns its id. For media and profiles, value is the path in the bundle. */
    public int add(int type, String name, String value) {
        resources.add(new Resource(type, name, value));
        return FIRST_ID + resources.size() - 1;
    }

    public byte[] toBytes() {
        int count = resources.size();
        int idTable = 128 + 8 + 12;
        int records = idTable + 8 + 8 * count;
        List<byte[]> bodies = new ArrayList<>();
        int size = records;
        for (int i = 0; i < count; i++) {
            byte[] body = record(resources.get(i), FIRST_ID + i);
            bodies.add(body);
            size += body.length;
        }
        ByteBuffer out = ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN);
        byte[] version = VERSION.getBytes(StandardCharsets.US_ASCII);
        out.put(version).put(new byte[128 - version.length]);
        out.putInt(size).putInt(1);
        out.put(tag("KEYS")).putInt(idTable).putInt(0);
        out.put(tag("IDSS")).putInt(count);
        int offset = records;
        for (int i = 0; i < count; i++) {
            out.putInt(FIRST_ID + i).putInt(offset);
            offset += bodies.get(i).length;
        }
        for (byte[] body : bodies) out.put(body);
        return out.array();
    }

    private static byte[] record(Resource resource, int id) {
        byte[] value = resource.value.getBytes(StandardCharsets.UTF_8);
        byte[] name = resource.name.getBytes(StandardCharsets.UTF_8);
        int size = 12 + 2 + value.length + 1 + 2 + name.length + 1;
        ByteBuffer out = ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN);
        // The record size counts what follows it.
        out.putInt(size - 4).putInt(resource.type).putInt(id);
        out.putShort((short) (value.length + 1)).put(value).put((byte) 0);
        out.putShort((short) (name.length + 1)).put(name).put((byte) 0);
        return out.array();
    }

    private static byte[] tag(String tag) {
        return tag.getBytes(StandardCharsets.US_ASCII);
    }

    // A check against restool's output: java OhResourcesIndex.java <resources.index> <label>
    public static void main(String[] args) throws Exception {
        byte[] expected = java.nio.file.Files.readAllBytes(java.nio.file.Paths.get(args[0]));
        OhResourcesIndex index = new OhResourcesIndex();
        index.add(TYPE_STRING, "app_name", args[1]);
        index.add(TYPE_MEDIA, "app_icon", "entry/resources/base/media/app_icon.png");
        if (args.length > 2) index.add(TYPE_PROFILE, "main_pages", "entry/resources/base/profile/main_pages.json");
        byte[] actual = index.toBytes();
        System.out.println(java.util.Arrays.equals(expected, actual) ? "IDENTICAL " + actual.length + " bytes"
                : "DIFFERENT: expected " + expected.length + ", wrote " + actual.length);
    }
}
