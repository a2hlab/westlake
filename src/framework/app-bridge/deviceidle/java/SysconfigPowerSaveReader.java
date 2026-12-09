/*
 * SysconfigPowerSaveReader.java
 *
 * The <allow-in-power-save> / <allow-in-power-save-except-idle> part of AOSP
 * SystemConfig (aosp.17 services/core/java/com/android/server/SystemConfig.java,
 * readPermissions + readPermissionsFromXml + readAllowInPowerSave*), for the
 * directories of this system's Android root.  SystemConfig itself lives in
 * services.jar and is not on an app's classpath.
 *
 * Same as AOSP:
 *   - per directory, every regular *.xml file, but etc/permissions/platform.xml
 *     is read LAST ("We'll read platform.xml last");
 *   - a file whose root element is neither <permissions> nor <config> is
 *     rejected as a whole (AOSP: XmlPullParserException, logged, file skipped);
 *   - only children of the root element count (AOSP skips the subtree of every
 *     tag it handles or does not know, so nested tags are never seen);
 *   - an entry without a package attribute is reported and skipped.
 * Different (design doc D-table):
 *   - files are read in name order; AOSP uses File.listFiles() order, which is
 *     unspecified.  The resulting sets are the same;
 *   - a malformed XML file contributes nothing; AOSP's pull parser keeps the
 *     entries it read before the error;
 *   - only this root's etc/sysconfig and etc/permissions are read; AOSP also
 *     reads vendor, odm, oem, product, system_ext and APEX partitions.
 *
 * Plain Java (javax.xml.parsers, present on Android and on the host JDK) so the
 * host test can run it on real files.
 */
package adapter.deviceidle;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;

import javax.xml.parsers.DocumentBuilderFactory;

import org.w3c.dom.Element;
import org.w3c.dom.Node;

final class SysconfigPowerSaveReader {

    static final String TAG_FULL = "allow-in-power-save";
    static final String TAG_EXCEPT_IDLE = "allow-in-power-save-except-idle";

    final Set<String> allowInPowerSave = new LinkedHashSet<>();
    final Set<String> allowInPowerSaveExceptIdle = new LinkedHashSet<>();

    private final Consumer<String> mWarn;

    SysconfigPowerSaveReader(Consumer<String> warn) {
        mWarn = warn;
    }

    /** SystemConfig.readPermissions for each directory, in the given order. */
    SysconfigPowerSaveReader readDirs(Collection<String> dirs) {
        for (String dir : dirs) {
            readDir(new File(dir));
        }
        return this;
    }

    private void readDir(File dir) {
        File[] files = dir.listFiles();
        if (files == null) {
            return;   // AOSP: a missing directory is skipped silently
        }
        Arrays.sort(files);
        File platformFile = null;
        List<File> others = new ArrayList<>();
        for (File f : files) {
            if (!f.isFile()) {
                continue;
            }
            if (f.getPath().endsWith("etc/permissions/platform.xml")) {
                platformFile = f;
                continue;
            }
            if (!f.getPath().endsWith(".xml")) {
                continue;
            }
            if (!f.canRead()) {
                mWarn.accept("permissions library file " + f + " cannot be read");
                continue;
            }
            others.add(f);
        }
        for (File f : others) {
            readFile(f);
        }
        if (platformFile != null) {
            readFile(platformFile);
        }
    }

    /** SystemConfig.readPermissionsFromXml, reduced to the two power-save tags. */
    void readFile(File f) {
        Element root;
        try {
            DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
            dbf.setNamespaceAware(false);
            javax.xml.parsers.DocumentBuilder db = dbf.newDocumentBuilder();
            // DefaultHandler: fatal errors still throw (reported below), nothing goes to stderr.
            db.setErrorHandler(new org.xml.sax.helpers.DefaultHandler());
            root = db.parse(f).getDocumentElement();
        } catch (Exception e) {
            mWarn.accept("Got exception parsing permissions " + f + ": " + e);
            return;
        }
        String rootName = root.getTagName();
        if (!"permissions".equals(rootName) && !"config".equals(rootName)) {
            mWarn.accept("Unexpected start tag in " + f + ": found " + rootName
                    + ", expected 'permissions' or 'config'");
            return;
        }
        for (Node n = root.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (n.getNodeType() != Node.ELEMENT_NODE) {
                continue;
            }
            Element e = (Element) n;
            String name = e.getTagName();
            boolean full = TAG_FULL.equals(name);
            if (!full && !TAG_EXCEPT_IDLE.equals(name)) {
                continue;
            }
            String pkg = e.hasAttribute("package") ? e.getAttribute("package") : null;
            if (pkg == null) {
                mWarn.accept("<" + name + "> without package in " + f);
                continue;
            }
            (full ? allowInPowerSave : allowInPowerSaveExceptIdle).add(pkg);
        }
    }
}
