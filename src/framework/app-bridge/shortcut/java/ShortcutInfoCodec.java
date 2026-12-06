/*
 * ShortcutInfoCodec.java
 *
 * Persisted form of one ShortcutInfo in the app's shortcut store.  The fields
 * and their treatment are AOSP 17 ShortcutPackage.saveShortcut (forBackup =
 * false) and ShortcutPackage.parseShortcut / parseIntent / parsePerson
 * (frameworks/base services/core/java/com/android/server/pm/
 * ShortcutPackage.java); the container is a JSON object instead of an XML
 * element, with the attribute names AOSP uses.  As in AOSP the Icon object
 * itself is never written (its bitmap went to a file, or it is a resource id
 * or a URI), PersistableBundles are written as they are
 * (PersistableBundle.writeToStream), intents as Intent.toUri(0) plus their
 * persistable extras, and getExcludedFromSurfaces is not written (AOSP does
 * not keep it; shortcuts excluded from the launcher are never stored).
 */
package adapter.shortcut;

import android.app.Person;
import android.content.ComponentName;
import android.content.Intent;
import android.content.LocusId;
import android.content.pm.ShortcutInfo;
import android.os.PersistableBundle;
import android.text.TextUtils;
import android.util.ArraySet;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.URISyntaxException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class ShortcutInfoCodec {

    private ShortcutInfoCodec() {}

    /** ShortcutPackage.saveShortcut (forBackup = false). */
    static String encode(ShortcutInfo si) {
        try {
            JSONObject o = new JSONObject();
            o.put("id", si.getId());
            putComponent(o, "activity", si.getActivity());
            putText(o, "title", si.getTitle());
            o.put("titleid", si.getTitleResId());
            putText(o, "titlename", si.getTitleResName());
            putText(o, "splash-screen-theme-name", si.getStartingThemeResName());
            putText(o, "text", si.getText());
            o.put("textid", si.getTextResId());
            putText(o, "textname", si.getTextResName());
            putText(o, "dmessage", si.getDisabledMessage());
            o.put("dmessageid", si.getDisabledMessageResourceId());
            putText(o, "dmessagename", si.getDisabledMessageResName());
            o.put("disabled-reason", si.getDisabledReason());
            o.put("timestamp", si.getLastChangedTimestamp());
            LocusId locusId = si.getLocusId();
            if (locusId != null) {
                o.put("locus-id", locusId.getId());
            }
            o.put("rank", si.getRank());
            o.put("flags", si.getFlags());
            o.put("icon-res", si.getIconResourceId());
            putText(o, "icon-resname", si.getIconResName());
            putText(o, "bitmap-path", si.getBitmapPath());
            putText(o, "icon-uri", si.getIconUri());

            Set<String> cat = si.getCategories();
            if (cat != null && cat.size() > 0) {
                JSONArray a = new JSONArray();
                for (String c : cat) a.put(c);
                o.put("categories", a);
            }
            Person[] persons = si.getPersons();
            if (persons != null && persons.length > 0) {
                JSONArray a = new JSONArray();
                for (Person p : persons) {
                    JSONObject po = new JSONObject();
                    putText(po, "name", p.getName());
                    putText(po, "uri", p.getUri());
                    putText(po, "key", p.getKey());
                    po.put("is-bot", p.isBot());
                    po.put("is-important", p.isImportant());
                    a.put(po);
                }
                o.put("person", a);
            }
            Intent[] intentsNoExtras = si.getIntentsNoExtras();
            PersistableBundle[] intentsExtras = si.getIntentPersistableExtrases();
            if (intentsNoExtras != null && intentsExtras != null) {
                JSONArray a = new JSONArray();
                for (int i = 0; i < intentsNoExtras.length; i++) {
                    JSONObject io = new JSONObject();
                    io.put("intent-base", intentsNoExtras[i].toUri(/* flags= */ 0));
                    putBundle(io, "extras", intentsExtras[i]);
                    a.put(io);
                }
                o.put("intent", a);
            }
            putBundle(o, "extras", si.getExtras());
            Map<String, Map<String, List<String>>> capabilityBindings = si.getCapabilityBindingsInternal();
            if (capabilityBindings != null && !capabilityBindings.isEmpty()) {
                JSONObject co = new JSONObject();
                for (Map.Entry<String, Map<String, List<String>>> e : capabilityBindings.entrySet()) {
                    JSONObject params = new JSONObject();
                    if (e.getValue() != null) {
                        for (Map.Entry<String, List<String>> p : e.getValue().entrySet()) {
                            JSONArray values = new JSONArray();
                            if (p.getValue() != null) for (String v : p.getValue()) values.put(v);
                            params.put(p.getKey(), values);
                        }
                    }
                    co.put(e.getKey(), params);
                }
                o.put("capability", co);
            }
            return o.toString();
        } catch (JSONException | IOException e) {
            throw new IllegalStateException("shortcut " + si.getId() + " cannot be encoded", e);
        }
    }

    /** ShortcutPackage.parseShortcut (fromBackup = false). */
    static ShortcutInfo decode(String encoded, String packageName, int userId) {
        try {
            JSONObject o = new JSONObject(encoded);
            String id = o.getString("id");
            ComponentName activity = parseComponent(o.optString("activity", null));
            int flags = o.optInt("flags");
            int disabledReason = o.optInt("disabled-reason");

            ArraySet<String> categories = null;
            JSONArray ca = o.optJSONArray("categories");
            if (ca != null) {
                categories = new ArraySet<>(ca.length());
                for (int i = 0; i < ca.length(); i++) categories.add(ca.getString(i));
            }
            ArrayList<Person> persons = new ArrayList<>();
            JSONArray pa = o.optJSONArray("person");
            if (pa != null) {
                for (int i = 0; i < pa.length(); i++) {
                    JSONObject po = pa.getJSONObject(i);
                    persons.add(new Person.Builder()
                            .setName(po.optString("name", null))
                            .setUri(po.optString("uri", null))
                            .setKey(po.optString("key", null))
                            .setBot(po.optBoolean("is-bot"))
                            .setImportant(po.optBoolean("is-important"))
                            .build());
                }
            }
            ArrayList<Intent> intents = new ArrayList<>();
            JSONArray ia = o.optJSONArray("intent");
            if (ia != null) {
                for (int i = 0; i < ia.length(); i++) {
                    JSONObject io = ia.getJSONObject(i);
                    Intent intent = parseIntentAttribute(io.optString("intent-base", null));
                    PersistableBundle extras = readBundle(io, "extras");
                    if (extras != null) {
                        ShortcutInfo.setIntentExtras(intent, extras);
                    }
                    intents.add(intent);
                }
            }
            Map<String, Map<String, List<String>>> capabilityBindings = null;
            JSONObject co = o.optJSONObject("capability");
            if (co != null) {
                capabilityBindings = new HashMap<>();
                for (Iterator<String> it = co.keys(); it.hasNext(); ) {
                    String name = it.next();
                    JSONObject params = co.getJSONObject(name);
                    Map<String, List<String>> pm = new HashMap<>();
                    for (Iterator<String> pit = params.keys(); pit.hasNext(); ) {
                        String key = pit.next();
                        JSONArray values = params.getJSONArray(key);
                        List<String> list = new ArrayList<>(values.length());
                        for (int i = 0; i < values.length(); i++) list.add(values.getString(i));
                        pm.put(key, list);
                    }
                    capabilityBindings.put(name, pm);
                }
            }
            if ((disabledReason == ShortcutInfo.DISABLED_REASON_NOT_DISABLED)
                    && ((flags & ShortcutInfo.FLAG_DISABLED) != 0)) {
                // A disabled shortcut without a reason was disabled by the publisher.
                disabledReason = ShortcutInfo.DISABLED_REASON_BY_APP;
            }
            String locusIdString = o.optString("locus-id", null);
            LocusId locusId = locusIdString == null ? null : new LocusId(locusIdString);
            return new ShortcutInfo(
                    userId, id, packageName, activity, /* icon= */ null,
                    o.optString("title", null), o.optInt("titleid"), o.optString("titlename", null),
                    o.optString("text", null), o.optInt("textid"), o.optString("textname", null),
                    o.optString("dmessage", null), o.optInt("dmessageid"), o.optString("dmessagename", null),
                    categories,
                    intents.toArray(new Intent[intents.size()]),
                    o.optInt("rank"), readBundle(o, "extras"), o.optLong("timestamp"), flags,
                    o.optInt("icon-res"), o.optString("icon-resname", null),
                    o.optString("bitmap-path", null), o.optString("icon-uri", null),
                    disabledReason, persons.toArray(new Person[persons.size()]), locusId,
                    o.optString("splash-screen-theme-name", null), capabilityBindings);
        } catch (JSONException | IOException e) {
            throw new IllegalArgumentException("malformed shortcut entry", e);
        }
    }

    // ---- ShortcutService.writeAttr / parse*Attribute equivalents ----

    private static void putText(JSONObject o, String name, CharSequence value) throws JSONException {
        if (TextUtils.isEmpty(value)) return;
        o.put(name, value.toString());
    }

    private static void putComponent(JSONObject o, String name, ComponentName comp) throws JSONException {
        if (comp == null) return;
        o.put(name, comp.flattenToString());
    }

    private static ComponentName parseComponent(String value) {
        if (TextUtils.isEmpty(value)) return null;
        return ComponentName.unflattenFromString(value);
    }

    /** ShortcutService.parseIntentAttribute: a missing or unparsable intent is ACTION_VIEW. */
    private static Intent parseIntentAttribute(String value) {
        Intent parsed = null;
        if (!TextUtils.isEmpty(value)) {
            try {
                parsed = Intent.parseUri(value, /* flags= */ 0);
            } catch (URISyntaxException e) {
                parsed = null;
            }
        }
        return parsed != null ? parsed : new Intent(Intent.ACTION_VIEW);
    }

    /** ShortcutService.writeTagExtra */
    private static void putBundle(JSONObject o, String name, PersistableBundle bundle)
            throws JSONException, IOException {
        if (bundle == null) return;
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        bundle.writeToStream(out);
        o.put(name, Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP));
    }

    private static PersistableBundle readBundle(JSONObject o, String name) throws IOException {
        String v = o.optString(name, null);
        if (v == null) return null;
        return PersistableBundle.readFromStream(new ByteArrayInputStream(Base64.decode(v, Base64.NO_WRAP)));
    }
}
