/*
 * ShortcutManifestParser.java
 *
 * Manifest shortcuts: the android.app.shortcuts meta-data XML of the app's
 * main activities, parsed as AOSP 17 ShortcutParser does
 * (frameworks/base services/core/java/com/android/server/pm/
 * ShortcutParser.java: parseShortcuts, parseShortcutsOneFile,
 * parseShortcutAttributes, createShortcutFromManifest, parseCategories).
 *
 * The inputs come from this process's PackageManager, which answers Android
 * packages from the real PackageParser (adapter.packagemanager
 * .AndroidPackageResolver): the main activities (ShortcutServiceAdapter
 * .queryActivities, the port of ShortcutService.queryActivities), the
 * activity's meta-data (getActivityInfo with GET_META_DATA) and the XML
 * (ActivityInfo.loadXmlMetaData).  Attributes are obtained against the
 * framework resources, as ShortcutParser does with system_server's context.
 *
 * <share-target> elements are skipped: their only reader is the system share
 * sheet asking ShortcutService.getShareTargets, which needs
 * MANAGE_APP_PREDICTIONS -- an app caller is refused before any share target is
 * read (see ShortcutLogic.getShareTargets).  Skipping them does not change the
 * shortcuts parsed: every <shortcut> starts with fresh categories.
 */
package adapter.shortcut;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ShortcutInfo;
import android.content.res.Resources;
import android.content.res.TypedArray;
import android.content.res.XmlResourceParser;
import android.text.TextUtils;
import android.util.ArraySet;
import android.util.AttributeSet;
import android.util.TypedValue;
import android.util.Xml;

import com.android.internal.R;

import org.xmlpull.v1.XmlPullParser;
import org.xmlpull.v1.XmlPullParserException;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

final class ShortcutManifestParser {

    static final String METADATA_KEY = "android.app.shortcuts";

    private static final String TAG_SHORTCUTS = "shortcuts";
    private static final String TAG_SHORTCUT = "shortcut";
    private static final String TAG_INTENT = "intent";
    private static final String TAG_CATEGORIES = "categories";
    private static final String TAG_SHARE_TARGET = "share-target";

    /** What the parser needs from the adapter. */
    interface Env {
        List<ResolveInfo> mainActivities(String packageName);
        ActivityInfo activityInfoWithMetadata(ComponentName activity);
        PackageManager packageManager();
        long currentTimeMillis();
        void logWarn(String message);
        void logError(String message, Throwable t);
        void logPartial(String key, String message);
    }

    private ShortcutManifestParser() {}

    /** ShortcutParser.parseShortcuts */
    static List<ShortcutInfo> parseShortcuts(Env env, String packageName, int userId, int maxShortcuts)
            throws IOException, XmlPullParserException {
        final List<ResolveInfo> activities = env.mainActivities(packageName);
        if (activities == null || activities.size() == 0) {
            return null;
        }
        List<ShortcutInfo> result = null;
        try {
            final int size = activities.size();
            for (int i = 0; i < size; i++) {
                final ActivityInfo activityInfoNoMetadata = activities.get(i).activityInfo;
                if (activityInfoNoMetadata == null) {
                    continue;
                }
                final ActivityInfo activityInfoWithMetadata =
                        env.activityInfoWithMetadata(activityInfoNoMetadata.getComponentName());
                if (activityInfoWithMetadata != null) {
                    result = parseShortcutsOneFile(env, activityInfoWithMetadata, packageName, userId,
                            maxShortcuts, result);
                }
            }
        } catch (RuntimeException e) {
            // Resource ID mismatch may cause various runtime exceptions when parsing XMLs.
            env.logError("wtf: Exception caught while parsing shortcut XML for package=" + packageName, e);
            return null;
        }
        return result;
    }

    /** ShortcutParser.parseShortcutsOneFile (share targets skipped, see the class comment). */
    private static List<ShortcutInfo> parseShortcutsOneFile(Env env, ActivityInfo activityInfo,
            String packageName, int userId, int maxShortcuts, List<ShortcutInfo> result)
            throws IOException, XmlPullParserException {
        XmlResourceParser parser = null;
        try {
            parser = activityInfo.loadXmlMetaData(env.packageManager(), METADATA_KEY);
            if (parser == null) {
                return result;
            }
            final ComponentName activity = new ComponentName(packageName, activityInfo.name);
            final AttributeSet attrs = Xml.asAttributeSet(parser);
            int type;
            int rank = 0;
            int numShortcuts = 0;
            ShortcutInfo currentShortcut = null;
            Set<String> categories = null;
            final ArrayList<Intent> intents = new ArrayList<>();
            int shareTargetDepth = -1;

            outer:
            while ((type = parser.next()) != XmlPullParser.END_DOCUMENT
                    && (type != XmlPullParser.END_TAG || parser.getDepth() > 0)) {
                final int depth = parser.getDepth();
                final String tag = parser.getName();

                if (shareTargetDepth >= 0) {
                    if (type == XmlPullParser.END_TAG && depth == shareTargetDepth) {
                        shareTargetDepth = -1;
                    }
                    continue;
                }

                // When a shortcut tag is closing, publish.
                if ((type == XmlPullParser.END_TAG) && (depth == 2) && (TAG_SHORTCUT.equals(tag))) {
                    if (currentShortcut == null) {
                        continue;   // Shortcut was invalid.
                    }
                    final ShortcutInfo si = currentShortcut;
                    currentShortcut = null;
                    if (si.isEnabled()) {
                        if (intents.size() == 0) {
                            env.logError("Shortcut " + si.getId() + " has no intent. Skipping it.", null);
                            continue;
                        }
                    } else {
                        // Just set the default intent to disabled shortcuts.
                        intents.clear();
                        intents.add(new Intent(Intent.ACTION_VIEW));
                    }
                    if (numShortcuts >= maxShortcuts) {
                        env.logError("More than " + maxShortcuts + " shortcuts found for "
                                + activityInfo.getComponentName() + ". Skipping the rest.", null);
                        return result;
                    }
                    // Same flag as what TaskStackBuilder adds.
                    intents.get(0).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                            | Intent.FLAG_ACTIVITY_CLEAR_TASK
                            | Intent.FLAG_ACTIVITY_TASK_ON_HOME);
                    try {
                        si.setIntents(intents.toArray(new Intent[intents.size()]));
                    } catch (RuntimeException e) {
                        env.logError("Shortcut's extras contain un-persistable values. Skipping it.", null);
                        continue;
                    }
                    intents.clear();
                    if (categories != null) {
                        si.setCategories(categories);
                        categories = null;
                    }
                    if (result == null) {
                        result = new ArrayList<>();
                    }
                    result.add(si);
                    numShortcuts++;
                    rank++;
                    continue;
                }

                if (type != XmlPullParser.START_TAG) {
                    continue;
                }
                if (depth == 1 && TAG_SHORTCUTS.equals(tag)) {
                    continue; // Root tag.
                }
                if (depth == 2 && TAG_SHORTCUT.equals(tag)) {
                    final ShortcutInfo si = parseShortcutAttributes(env, attrs, packageName, activity,
                            userId, rank);
                    if (si == null) {
                        continue;   // Shortcut was invalid.
                    }
                    if (result != null) {
                        for (int i = result.size() - 1; i >= 0; i--) {
                            if (si.getId().equals(result.get(i).getId())) {
                                env.logError("Duplicate shortcut ID detected. Skipping it.", null);
                                continue outer;
                            }
                        }
                    }
                    currentShortcut = si;
                    categories = null;
                    continue;
                }
                if (depth == 2 && TAG_SHARE_TARGET.equals(tag)) {
                    env.logPartial("share-target", "<share-target> of " + activity.flattenToShortString()
                            + " is not kept: only the system share sheet reads it, through"
                            + " getShareTargets, which an app caller cannot use");
                    shareTargetDepth = depth;
                    continue;
                }
                if (depth == 3 && TAG_INTENT.equals(tag)) {
                    if ((currentShortcut == null) || !currentShortcut.isEnabled()) {
                        env.logError("Ignoring excessive intent tag.", null);
                        continue;
                    }
                    final Intent intent = Intent.parseIntent(Resources.getSystem(), parser, attrs);
                    if (TextUtils.isEmpty(intent.getAction())) {
                        env.logError("Shortcut intent action must be provided. activity=" + activity, null);
                        currentShortcut = null; // Invalidate the current shortcut.
                        continue;
                    }
                    intents.add(intent);
                    continue;
                }
                if (depth == 3 && TAG_CATEGORIES.equals(tag)) {
                    if ((currentShortcut == null) || (currentShortcut.getCategories() != null)) {
                        continue;
                    }
                    final String name = parseCategories(env, attrs);
                    if (TextUtils.isEmpty(name)) {
                        env.logError("Empty category found. activity=" + activity, null);
                        continue;
                    }
                    if (categories == null) {
                        categories = new ArraySet<>();
                    }
                    categories.add(name);
                    continue;
                }
                env.logWarn(String.format("Invalid tag '%s' found at depth %d", tag, depth));
            }
        } finally {
            if (parser != null) {
                parser.close();
            }
        }
        return result;
    }

    /** ShortcutParser.parseCategories */
    private static String parseCategories(Env env, AttributeSet attrs) {
        final TypedArray sa = Resources.getSystem().obtainAttributes(attrs, R.styleable.ShortcutCategories);
        try {
            if (sa.getType(R.styleable.ShortcutCategories_name) == TypedValue.TYPE_STRING) {
                return sa.getNonResourceString(R.styleable.ShortcutCategories_name);
            } else {
                env.logWarn("android:name for shortcut category must be string literal.");
                return null;
            }
        } finally {
            sa.recycle();
        }
    }

    /** ShortcutParser.parseShortcutAttributes */
    private static ShortcutInfo parseShortcutAttributes(Env env, AttributeSet attrs, String packageName,
            ComponentName activity, int userId, int rank) {
        final Resources res = Resources.getSystem();
        final TypedArray sa = res.obtainAttributes(attrs, R.styleable.Shortcut);
        try {
            if (sa.getType(R.styleable.Shortcut_shortcutId) != TypedValue.TYPE_STRING) {
                env.logWarn("android:shortcutId must be string literal. activity=" + activity);
                return null;
            }
            final String id = sa.getNonResourceString(R.styleable.Shortcut_shortcutId);
            final boolean enabled = sa.getBoolean(R.styleable.Shortcut_enabled, true);
            final int iconResId = sa.getResourceId(R.styleable.Shortcut_icon, 0);
            final int titleResId = sa.getResourceId(R.styleable.Shortcut_shortcutShortLabel, 0);
            final int textResId = sa.getResourceId(R.styleable.Shortcut_shortcutLongLabel, 0);
            final int disabledMessageResId = sa.getResourceId(R.styleable.Shortcut_shortcutDisabledMessage, 0);
            final int splashScreenThemeResId = sa.getResourceId(R.styleable.Shortcut_splashScreenTheme, 0);
            final String splashScreenThemeResName = splashScreenThemeResId != 0
                    ? res.getResourceName(splashScreenThemeResId)
                    : null;
            if (TextUtils.isEmpty(id)) {
                env.logWarn("android:shortcutId must be provided. activity=" + activity);
                return null;
            }
            if (titleResId == 0) {
                env.logWarn("android:shortcutShortLabel must be provided. activity=" + activity);
                return null;
            }
            // createShortcutFromManifest
            final int flags = (enabled ? ShortcutInfo.FLAG_MANIFEST : ShortcutInfo.FLAG_DISABLED)
                    | ShortcutInfo.FLAG_IMMUTABLE
                    | ((iconResId != 0) ? ShortcutInfo.FLAG_HAS_ICON_RES : 0);
            final int disabledReason = enabled ? ShortcutInfo.DISABLED_REASON_NOT_DISABLED
                    : ShortcutInfo.DISABLED_REASON_BY_APP;
            return new ShortcutInfo(
                    userId, id, packageName, activity,
                    null, // icon
                    null, titleResId, null,
                    null, textResId, null,
                    null, disabledMessageResId, null,
                    null, // categories
                    null, // intent
                    rank,
                    null, // extras
                    env.currentTimeMillis(),
                    flags,
                    iconResId,
                    null, // icon res name
                    null, // bitmap path
                    null, // icon Url
                    disabledReason,
                    null /* persons */,
                    null /* locusId */,
                    splashScreenThemeResName,
                    null /* capabilityBindings */);
        } finally {
            sa.recycle();
        }
    }
}
