#!/usr/bin/env python3
# host-suite: darwin-safe
"""Behavioral host test and mutation suite for r5u:
  1. Fix A (SettingsConfigBridge + ContentProviderBridge):
     - LIST_config returns a Bundle carrying Settings.NameValueTable.VALUE = HashMap<String,String>
       plus SettingsGenerationRegistry tracker fields (_track_generation, _generation_index,
       _generation) when requested so AOSP Settings.NameValueCache caches empty DeviceConfig
       namespaces in-process without falling through to nativeCall().
     - LIST_namespaces_config returns HashSet<String> under Settings.NameValueTable.VALUE.
     - GET_SYNC_DISABLED_MODE_config returns config_get_sync_disabled_mode_return = 0.
     - Privileged DeviceConfig write/reset/monitor methods fail closed with SecurityException.
     - Non-config methods return null so GET_*/PUT_* and fallback paths remain untouched.
  2. Fix B (GmsPackageTrust public zero-permission GMS provider admission):
     - Admits official pinned GMS's manifest-public, zero-permission providers:
       com.google.android.gms.chimera, com.google.android.chimera,
       com.google.android.gms.fonts (FontsProvider),
       com.google.android.gms.auth.accounts (AccountContentProvider).
     - Keeps Triad-only GmsPackageTrust.provider() untouched, excludes Triad callers from
       the public lane, requires exported + unprotected + pinned GMS + same OH user +
       bracketed enabled caller check, and keeps phenotype / gservices / settings DENIED.
  3. Fix C (SubscriptionManagerAdapter + OHServiceManager "isub" route):
     - Real-routes "isub" in OHServiceManager to adapter.telephony.SubscriptionManagerAdapter.
     - Implements AOSP 17 0-SIM contract: emptyList (never null), empty int[0], count=0,
       INVALID_SUBSCRIPTION_ID / INVALID_PHONE_INDEX / INVALID_SIM_SLOT_INDEX (-1),
       empty string phone numbers, false capability/membership booleans, and SecurityException
       via AdapterLog.systemOnly on privileged mutators/backups.

Run: python3 tool/tests/host_r5u_settings_config_gms_providers_isub_test.py [--selftest-mutations]
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

CONFIG_BRIDGE = "src/framework/app-bridge/contentprovider/java/SettingsConfigBridge.java"
CP_BRIDGE = "src/framework/app-bridge/contentprovider/java/ContentProviderBridge.java"
GEN_REG = "src/framework/app-bridge/contentprovider/java/SettingsGenerationRegistry.java"
TRUST = "src/framework/app-bridge/package-manager/java/GmsPackageTrust.java"
IDENTITY = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
ISUB_ADAPTER = "src/framework/app-bridge/telephony/java/SubscriptionManagerAdapter.java"
OH_SM = "src/framework/app-bridge/core/java/OHServiceManager.java"

MUTANTS = [
    # Fix A: SettingsConfigBridge & ContentProviderBridge dispatch
    (
        "R5U_A1_list_config_drops_value_map",
        CONFIG_BRIDGE,
        '                reply.putSerializable(Settings.NameValueTable.VALUE, new HashMap<String, String>());',
        '                // dropped value map',
    ),
    (
        "R5U_A2_list_config_drops_generation_tracker",
        CONFIG_BRIDGE,
        '                        reg.addGenerationData(reply, prefix != null ? prefix : "");',
        '                        // dropped tracker attachment',
    ),
    (
        "R5U_A3_list_namespaces_returns_map_instead_of_set",
        CONFIG_BRIDGE,
        '                reply.putSerializable(Settings.NameValueTable.VALUE, new HashSet<String>());',
        '                reply.putSerializable(Settings.NameValueTable.VALUE, new HashMap<String, String>());',
    ),
    (
        "R5U_A4_sync_disabled_mode_wrong_value",
        CONFIG_BRIDGE,
        '                reply.putInt(KEY_GET_SYNC_DISABLED_MODE_RETURN, SYNC_DISABLED_MODE_NONE);',
        '                reply.putInt(KEY_GET_SYNC_DISABLED_MODE_RETURN, 1);',
    ),
    (
        "R5U_A5_set_all_config_allows_unprivileged_write",
        CONFIG_BRIDGE,
        '            case CALL_METHOD_SET_ALL_CONFIG:\n'
        '            case CALL_METHOD_SET_SYNC_DISABLED_MODE_CONFIG:\n'
        '            case CALL_METHOD_DELETE_CONFIG:\n'
        '            case CALL_METHOD_RESET_CONFIG:\n'
        '                throw new SecurityException("Permission denial: writing to settings requires: "\n'
        '                        + "android.permission.WRITE_DEVICE_CONFIG");',
        '            case CALL_METHOD_SET_ALL_CONFIG:\n'
        '            case CALL_METHOD_SET_SYNC_DISABLED_MODE_CONFIG:\n'
        '            case CALL_METHOD_DELETE_CONFIG:\n'
        '            case CALL_METHOD_RESET_CONFIG:\n'
        '                return Bundle.EMPTY;',
    ),
    (
        "R5U_A6_monitor_callback_allows_unprivileged",
        CONFIG_BRIDGE,
        '            case CALL_METHOD_REGISTER_MONITOR_CALLBACK_CONFIG:\n'
        '            case CALL_METHOD_UNREGISTER_MONITOR_CALLBACK_CONFIG:\n'
        '                throw new SecurityException("Permission denial: monitoring device config requires: "\n'
        '                        + "android.permission.MONITOR_DEVICE_CONFIG_ACCESS");',
        '            case CALL_METHOD_REGISTER_MONITOR_CALLBACK_CONFIG:\n'
        '            case CALL_METHOD_UNREGISTER_MONITOR_CALLBACK_CONFIG:\n'
        '                return Bundle.EMPTY;',
    ),
    (
        "R5U_A7_cp_bridge_skips_settings_config_dispatch",
        CP_BRIDGE,
        '            Bundle configReply = SettingsConfigBridge.call(method, extras,\n'
        '                    () -> generationRegistry("config"));\n'
        '            if (configReply != null) return configReply;',
        '            // removed SettingsConfigBridge dispatch',
    ),
    # Fix B: GmsPackageTrust public zero-permission GMS providers
    (
        "R5U_B1_fonts_authority_missing",
        TRUST,
        '                || "com.google.android.gms.fonts".equals(authority)\n',
        '                || false\n',
    ),
    (
        "R5U_B2_auth_accounts_authority_missing",
        TRUST,
        '                || "com.google.android.gms.auth.accounts".equals(authority);',
        '                || false;',
    ),
    (
        "R5U_B3_public_lane_admits_phenotype",
        TRUST,
        '                || "com.google.android.gms.auth.accounts".equals(authority);',
        '                || "com.google.android.gms.auth.accounts".equals(authority)\n'
        '                || "com.google.android.gms.phenotype".equals(authority);',
    ),
    (
        "R5U_B4_public_lane_allows_spoofed_gms_client",
        TRUST,
        '                && gmsPin != null && gmsPin.equals(owner.signerFingerprint);',
        '                && gmsPin != null;',
    ),
    (
        "R5U_B5_public_lane_allows_triad_bypass",
        TRUST,
        '                || corePin(caller.packageName) != null) {',
        '                || false) {',
    ),
    # Fix C: SubscriptionManagerAdapter & OHServiceManager "isub"
    (
        "R5U_C1_isub_route_missing_in_oh_sm",
        OH_SM,
        '            case "isub":\n'
        '                return getAdapterBinder("adapter.telephony.SubscriptionManagerAdapter");',
        '            // removed isub route',
    ),
    (
        "R5U_C2_active_sub_list_returns_null",
        ISUB_ADAPTER,
        '    public List<SubscriptionInfo> getActiveSubscriptionInfoList(String callingPackage,\n'
        '            String callingFeatureId, boolean isForAllProfiles) throws RemoteException {\n'
        '        return Collections.emptyList();\n'
        '    }',
        '    public List<SubscriptionInfo> getActiveSubscriptionInfoList(String callingPackage,\n'
        '            String callingFeatureId, boolean isForAllProfiles) throws RemoteException {\n'
        '        return null;\n'
        '    }',
    ),
    (
        "R5U_C3_default_sub_id_returns_zero",
        ISUB_ADAPTER,
        '    public int getDefaultSubId() throws RemoteException {\n'
        '        return SubscriptionManager.INVALID_SUBSCRIPTION_ID;\n'
        '    }',
        '    public int getDefaultSubId() throws RemoteException {\n'
        '        return 0;\n'
        '    }',
    ),
    (
        "R5U_C4_phone_number_returns_null",
        ISUB_ADAPTER,
        '    public String getPhoneNumber(int subId, int source, String callingPackage,\n'
        '            String callingFeatureId) throws RemoteException {\n'
        '        return "";\n'
        '    }',
        '    public String getPhoneNumber(int subId, int source, String callingPackage,\n'
        '            String callingFeatureId) throws RemoteException {\n'
        '        return null;\n'
        '    }',
    ),
    (
        "R5U_C5_set_default_data_sub_id_allows_unprivileged",
        ISUB_ADAPTER,
        '    public void setDefaultDataSubId(int subId) throws RemoteException {\n'
        '        throw AdapterLog.systemOnly(TAG, "setDefaultDataSubId");\n'
        '    }',
        '    public void setDefaultDataSubId(int subId) throws RemoteException {\n'
        '        // silently allowed\n'
        '    }',
    ),
]

FIXTURES = {
    "adapter/core/AdapterLog.java": """package adapter.core;
public final class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void d(String t, String m) {}
    public static SecurityException systemOnly(String t, String m) {
        return new SecurityException("systemOnly: " + t + "." + m);
    }
}
""",
    "adapter/core/GmsM403Flags.java": """package adapter.core;
public final class GmsM403Flags {
    public static boolean anyEnabled() { return true; }
    public static boolean visibility() { return true; }
}
""",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.packagemanager.BmsInstallationIdentity;
public final class GmsM403Runtime {
    public static BmsInstallationIdentity principal() { return null; }
}
""",
    "adapter/activity/D2OperationPermission.java": """package adapter.activity;
public final class D2OperationPermission {
    public static boolean hasOperationScope() { return false; }
    public static String authenticatedPackage() { return null; }
}
""",
    "adapter/packagemanager/GmsBmsCatalogue.java": """package adapter.packagemanager;
import java.util.*;
public final class GmsBmsCatalogue {
    public static final class Entry {
        public final BmsInstallationIdentity identity;
        public boolean enabled;
        public String fingerprint;
        public Entry(BmsInstallationIdentity id, boolean en, String fp) {
            identity = id; enabled = en; fingerprint = fp;
        }
    }
    public static final Map<String, Entry> rows = new HashMap<>();
    public static int reads;
    public static GmsBmsCatalogue current(boolean m403) {
        reads++;
        return new GmsBmsCatalogue(new HashMap<>(rows));
    }
    private final Map<String, Entry> snap;
    private GmsBmsCatalogue(Map<String, Entry> s) { snap = s; }
    public Entry get(String pkg) { return snap.get(pkg); }
}
""",
    "android/os/Binder.java": """package android.os;
public class Binder {
    public static int getCallingUid() { return 20010121; }
    public static int getCallingPid() { return 1000; }
}
""",
    "android/os/Process.java": """package android.os;
public final class Process {
    public static int myUid() { return 20010121; }
    public static int myPid() { return 1000; }
}
""",
    "android/os/RemoteException.java": """package android.os;
public class RemoteException extends Exception {}
""",
    "android/os/ParcelUuid.java": """package android.os;
public final class ParcelUuid {}
""",
    "android/os/UserHandle.java": """package android.os;
public final class UserHandle {}
""",
    "android/os/Parcel.java": """package android.os;
public final class Parcel {
    public Object value;
    public static Parcel obtain() { return new Parcel(); }
    public void setDataPosition(int pos) {}
    public void recycle() {}
}
""",
    "android/os/Bundle.java": """package android.os;
import java.io.Serializable;
import java.util.HashMap;
public final class Bundle {
    public static final Bundle EMPTY = new Bundle();
    private final HashMap<String, Object> map = new HashMap<>();
    public void putString(String k, String v) { map.put(k, v); }
    public String getString(String k) { return (String) map.get(k); }
    public void putInt(String k, int v) { map.put(k, v); }
    public int getInt(String k, int d) { Object v = map.get(k); return v instanceof Integer ? (Integer) v : d; }
    public void putSerializable(String k, Serializable v) { map.put(k, v); }
    public Serializable getSerializable(String k) { return (Serializable) map.get(k); }
    public void putParcelable(String k, Object v) { map.put(k, v); }
    public Object getParcelable(String k) { return map.get(k); }
    public boolean containsKey(String k) { return map.containsKey(k); }
}
""",
    "android/provider/Settings.java": """package android.provider;
public final class Settings {
    public static final String CALL_METHOD_TRACK_GENERATION_KEY = "_track_generation";
    public static final String CALL_METHOD_GENERATION_INDEX_KEY = "_generation_index";
    public static final String CALL_METHOD_GENERATION_KEY = "_generation";
    public static final class NameValueTable {
        public static final String VALUE = "value";
    }
}
""",
    "android/util/ArrayMap.java": """package android.util;
public class ArrayMap<K, V> extends java.util.LinkedHashMap<K, V> {}
""",
    "android/util/MemoryIntArray.java": """package android.util;
import java.io.IOException;
public final class MemoryIntArray {
    private final int[] slots;
    public MemoryIntArray(int size) throws IOException { slots = new int[size]; }
    private MemoryIntArray(int[] shared) { slots = shared; }
    public static int getMaxSize() { return 64; }
    public int size() { return slots.length; }
    public int get(int index) throws IOException { return slots[index]; }
    public void set(int index, int value) throws IOException { slots[index] = value; }
    public void writeToParcel(android.os.Parcel parcel, int flags) { parcel.value = slots; }
    public void close() throws IOException {}
    public static final Creator CREATOR = new Creator();
    public static final class Creator {
        public MemoryIntArray createFromParcel(android.os.Parcel parcel) {
            return new MemoryIntArray((int[]) parcel.value);
        }
    }
}
""",
    "android/telephony/SubscriptionInfo.java": "package android.telephony;\npublic final class SubscriptionInfo {}\n",
    "android/telephony/SubscriptionPlan.java": "package android.telephony;\npublic final class SubscriptionPlan {}\n",
    "android/telephony/SubscriptionManager.java": """package android.telephony;
public final class SubscriptionManager {
    public static final int INVALID_SUBSCRIPTION_ID = -1;
    public static final int INVALID_PHONE_INDEX = -1;
    public static final int INVALID_SIM_SLOT_INDEX = -1;
}
""",
    "com/android/internal/telephony/ISetOpportunisticDataCallback.java":
        "package com.android.internal.telephony;\npublic interface ISetOpportunisticDataCallback {}\n",
    "com/android/internal/telephony/ISub.java": """package com.android.internal.telephony;
import android.os.*;
import android.telephony.*;
import java.util.List;
public interface ISub {
    abstract class Stub extends Binder implements ISub {}
    int addSubInfo(String a, String b, int c, int d) throws RemoteException;
    void addSubscriptionsIntoGroup(int[] a, ParcelUuid b, String c) throws RemoteException;
    boolean canDisablePhysicalSubscription() throws RemoteException;
    boolean canManageSubscriptionAsUser(SubscriptionInfo a, String b, UserHandle c) throws RemoteException;
    ParcelUuid createSubscriptionGroup(int[] a, String b) throws RemoteException;
    List<SubscriptionInfo> getAccessibleSubscriptionInfoList(String a) throws RemoteException;
    int getActiveDataSubscriptionId() throws RemoteException;
    int[] getActiveSubIdList(boolean a) throws RemoteException;
    int getActiveSubInfoCount(String a, String b, boolean c) throws RemoteException;
    int getActiveSubInfoCountMax() throws RemoteException;
    SubscriptionInfo getActiveSubscriptionInfo(int a, String b, String c) throws RemoteException;
    SubscriptionInfo getActiveSubscriptionInfoForIccId(String a, String b, String c) throws RemoteException;
    SubscriptionInfo getActiveSubscriptionInfoForSimSlotIndex(int a, String b, String c) throws RemoteException;
    List<SubscriptionInfo> getActiveSubscriptionInfoList(String a, String b, boolean c) throws RemoteException;
    byte[] getAllPlatformManagedPinsForBackup() throws RemoteException;
    List<SubscriptionInfo> getAllSubInfoList(String a, String b) throws RemoteException;
    List<SubscriptionInfo> getAvailableSubscriptionInfoList(String a, String b) throws RemoteException;
    int getDefaultDataSubId() throws RemoteException;
    int getDefaultSmsSubId() throws RemoteException;
    int getDefaultSmsSubIdAsUser(int a) throws RemoteException;
    int getDefaultSubId() throws RemoteException;
    int getDefaultSubIdAsUser(int a) throws RemoteException;
    int getDefaultVoiceSubId() throws RemoteException;
    int getDefaultVoiceSubIdAsUser(int a) throws RemoteException;
    int getEnabledSubscriptionId(int a) throws RemoteException;
    SubscriptionPlan[] getEnrollableSubscriptionPlans(int a, String b) throws RemoteException;
    String getEnrollableSubscriptionPlansOwner(int a) throws RemoteException;
    String getLastKnownPhoneNumberFromFirstAvailableSource(int a, String b, String c) throws RemoteException;
    List<SubscriptionInfo> getOpportunisticSubscriptions(String a, String b) throws RemoteException;
    int getPhoneId(int a) throws RemoteException;
    String getPhoneNumber(int a, int b, String c, String d) throws RemoteException;
    String getPhoneNumberFromFirstAvailableSource(int a, String b, String c) throws RemoteException;
    int getPreferredDataSubscriptionId() throws RemoteException;
    int getSlotIndex(int a) throws RemoteException;
    int getSubId(int a) throws RemoteException;
    List<SubscriptionInfo> getSubscriptionInfoListAssociatedWithUser(UserHandle a) throws RemoteException;
    String getSubscriptionProperty(int a, String b, String c, String d) throws RemoteException;
    UserHandle getSubscriptionUserHandle(int a) throws RemoteException;
    List<SubscriptionInfo> getSubscriptionsInGroup(ParcelUuid a, String b, String c) throws RemoteException;
    boolean isActiveSubId(int a, String b, String c) throws RemoteException;
    boolean isSubscriptionAssociatedWithCallingUser(int a, String b, String c) throws RemoteException;
    boolean isSubscriptionAssociatedWithUser(int a, UserHandle b) throws RemoteException;
    boolean isSubscriptionEnabled(int a) throws RemoteException;
    boolean removeSubInfo(String a, int b) throws RemoteException;
    void removeSubscriptionsFromGroup(int[] a, ParcelUuid b, String c) throws RemoteException;
    void requestEmbeddedSubscriptionInfoListRefresh(int a) throws RemoteException;
    void restoreAllSimSpecificSettingsFromBackup(byte[] a) throws RemoteException;
    void restorePlatformManagedSimPins(byte[] a) throws RemoteException;
    int setDataRoaming(int a, int b) throws RemoteException;
    void setDefaultDataSubId(int a) throws RemoteException;
    void setDefaultSmsSubId(int a) throws RemoteException;
    void setDefaultVoiceSubId(int a) throws RemoteException;
    int setDeviceToDeviceStatusSharing(int a, int b) throws RemoteException;
    int setDeviceToDeviceStatusSharingContacts(String a, int b) throws RemoteException;
    int setDisplayNameUsingSrc(String a, int b, int c) throws RemoteException;
    int setDisplayNumber(String a, int b) throws RemoteException;
    void setEnrollableSubscriptionPlans(int a, SubscriptionPlan[] b, long c, String d) throws RemoteException;
    void setGroupOwner(int a, String b) throws RemoteException;
    int setIconTint(int a, int b) throws RemoteException;
    int setOpportunistic(boolean a, int b, String c) throws RemoteException;
    void setPhoneNumber(int a, int b, String c, String d, String e) throws RemoteException;
    void setPreferredDataSubscriptionId(int a, boolean b, ISetOpportunisticDataCallback c) throws RemoteException;
    void setSubscriptionProperty(int a, String b, String c) throws RemoteException;
    int setSubscriptionUserHandle(UserHandle a, int b) throws RemoteException;
    void setTransferStatus(int a, int b) throws RemoteException;
    void setUiccApplicationsEnabled(boolean a, int b) throws RemoteException;
    int setUsageSetting(int a, int b, String c) throws RemoteException;
}
""",
    "adapter/contentprovider/R5uProbe.java": """package adapter.contentprovider;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsBmsCatalogue;
import adapter.packagemanager.GmsPackageTrust;
import adapter.telephony.SubscriptionManagerAdapter;
import android.os.Bundle;
import android.os.ParcelUuid;
import android.os.UserHandle;
import android.provider.Settings;
import android.telephony.SubscriptionManager;
import android.util.MemoryIntArray;
import java.util.HashMap;
import java.util.HashSet;

public final class R5uProbe {
    private static int passed;

    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
        passed++;
    }

    private interface Throwing { void run() throws Exception; }

    private static void expectSecurity(Throwing r, String msg) {
        try {
            r.run();
        } catch (SecurityException expected) {
            passed++;
            return;
        } catch (Exception other) {
            throw new AssertionError(msg + ": unexpected " + other);
        }
        throw new AssertionError(msg + ": expected SecurityException");
    }

    public static void main(String[] args) throws Exception {
        // =================================================================
        // 1. Fix A: SettingsConfigBridge (LIST_config, generation tracker,
        //    LIST_namespaces_config, GET_SYNC_DISABLED_MODE_config, writes)
        // =================================================================
        SettingsGenerationRegistry reg = new SettingsGenerationRegistry("config");
        Bundle listExtras = new Bundle();
        listExtras.putString("_prefix", "runtime_native/");
        listExtras.putString(Settings.CALL_METHOD_TRACK_GENERATION_KEY, null);

        Bundle listReply = SettingsConfigBridge.call("LIST_config", listExtras, () -> reg);
        check(listReply != null, "A1: LIST_config returns non-null Bundle");
        Object mapVal = listReply.getSerializable(Settings.NameValueTable.VALUE);
        check(mapVal instanceof HashMap && ((HashMap<?, ?>) mapVal).isEmpty(),
                "A2: LIST_config carries empty HashMap under Settings.NameValueTable.VALUE");
        check(listReply.getParcelable(Settings.CALL_METHOD_TRACK_GENERATION_KEY) instanceof MemoryIntArray,
                "A3: LIST_config attaches MemoryIntArray tracker when requested");
        int idx0 = listReply.getInt(Settings.CALL_METHOD_GENERATION_INDEX_KEY, -1);
        check(idx0 >= 0 && listReply.getInt(Settings.CALL_METHOD_GENERATION_KEY, -1) == 0,
                "A4: LIST_config sets valid generation index and initial generation 0");
        // Second call for same prefix reuses the exact same generation slot!
        Bundle listReply2 = SettingsConfigBridge.call("LIST_config", listExtras, () -> reg);
        check(listReply2.getInt(Settings.CALL_METHOD_GENERATION_INDEX_KEY, -1) == idx0,
                "A5: repeated LIST_config for same prefix reuses slot index");
        // Different prefix gets distinct slot
        Bundle otherPrefix = new Bundle();
        otherPrefix.putString("_prefix", "activity_manager/");
        otherPrefix.putString(Settings.CALL_METHOD_TRACK_GENERATION_KEY, null);
        Bundle listReply3 = SettingsConfigBridge.call("LIST_config", otherPrefix, () -> reg);
        check(listReply3.getInt(Settings.CALL_METHOD_GENERATION_INDEX_KEY, -1) != idx0,
                "A6: distinct prefix gets distinct generation slot");
        // Untracked call omits tracker fields
        Bundle untracked = SettingsConfigBridge.call("LIST_config", null, () -> reg);
        check(untracked != null && untracked.getSerializable("value") instanceof HashMap
                && untracked.getParcelable(Settings.CALL_METHOD_TRACK_GENERATION_KEY) == null,
                "A7: LIST_config without _track_generation omits tracker");

        // LIST_namespaces_config returns HashSet<String>
        Bundle nsReply = SettingsConfigBridge.call("LIST_namespaces_config", null, () -> reg);
        check(nsReply != null && nsReply.getSerializable("value") instanceof HashSet
                && ((HashSet<?>) nsReply.getSerializable("value")).isEmpty(),
                "A8: LIST_namespaces_config returns empty HashSet under value");

        // GET_SYNC_DISABLED_MODE_config returns 0 (SYNC_DISABLED_MODE_NONE)
        Bundle syncReply = SettingsConfigBridge.call("GET_SYNC_DISABLED_MODE_config", null, () -> reg);
        check(syncReply != null && syncReply.getInt("config_get_sync_disabled_mode_return", -1) == 0,
                "A9: GET_SYNC_DISABLED_MODE_config returns 0");

        // Privileged DeviceConfig mutators & monitors fail closed with SecurityException
        for (String m : new String[] {
                "SET_ALL_config", "SET_SYNC_DISABLED_MODE_config",
                "DELETE_config", "RESET_config",
                "REGISTER_MONITOR_CALLBACK_config", "UNREGISTER_MONITOR_CALLBACK_config"}) {
            expectSecurity(() -> SettingsConfigBridge.call(m, null, () -> reg), "A10: " + m + " denied");
        }
        // Non-config methods return null (untouched)
        check(SettingsConfigBridge.call("GET_global", null, () -> reg) == null, "A11: GET_global ignored");
        check(SettingsConfigBridge.call("PUT_global", null, () -> reg) == null, "A12: PUT_global ignored");
        check(SettingsConfigBridge.call("UNKNOWN", null, () -> reg) == null, "A13: unknown ignored");
        check(SettingsConfigBridge.call(null, null, () -> reg) == null, "A14: null ignored");

        // =================================================================
        // 2. Fix B: GmsPackageTrust public zero-permission GMS providers
        // =================================================================
        String GMS = "com.google.android.gms";
        String PLAY = "com.android.vending";
        String TR = "com.google.android.apps.translate";
        String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
        String PLAY_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
        String TR_PIN = "11223344556677889900aabbccddeeff11223344556677889900aabbccddeeff";

        BmsInstallationIdentity gms = new BmsInstallationIdentity(GMS, 20010202, 1L, 1L, "/data/gms", GMS_PIN);
        BmsInstallationIdentity spoofGms = new BmsInstallationIdentity(GMS, 20010202, 1L, 1L, "/data/gms", "deadbeef");
        BmsInstallationIdentity play = new BmsInstallationIdentity(PLAY, 20010203, 1L, 1L, "/data/play", PLAY_PIN);
        BmsInstallationIdentity tr = new BmsInstallationIdentity(TR, 20010121, 1L, 1L, "/data/tr", TR_PIN);
        BmsInstallationIdentity crossUserTr = new BmsInstallationIdentity(TR, 40010121, 1L, 1L, "/data/tr", TR_PIN);

        GmsBmsCatalogue.rows.clear();
        GmsBmsCatalogue.rows.put(GMS, new GmsBmsCatalogue.Entry(gms, true, GMS_PIN));
        GmsBmsCatalogue.rows.put(PLAY, new GmsBmsCatalogue.Entry(play, true, PLAY_PIN));
        GmsBmsCatalogue.rows.put(TR, new GmsBmsCatalogue.Entry(tr, true, TR_PIN));

        for (String auth : new String[] {
                "com.google.android.gms.chimera",
                "com.google.android.chimera",
                "com.google.android.gms.fonts",
                "com.google.android.gms.auth.accounts"}) {
            check(GmsPackageTrust.isPublicGmsChimeraAuthority(auth), "B1: admitted authority " + auth);
            check(GmsPackageTrust.publicGmsChimeraProvider(auth, tr, gms, GMS, true, true, false),
                    "B2: client-side admits " + auth + " for verified app -> pinned GMS");
            GmsBmsCatalogue.reads = 0;
            check(GmsPackageTrust.publicGmsChimeraProvider(auth, tr, gms, GMS, true, true, true),
                    "B3: server-side admits " + auth + " for verified app -> pinned GMS");
            check(GmsBmsCatalogue.reads == 2, "B4: server-side bracketed in exactly 2 catalogue reads for " + auth);
            check(!GmsPackageTrust.publicGmsChimeraProvider(auth, tr, spoofGms, GMS, true, true, false),
                    "B5: client rejects spoofed GMS signer on " + auth);
            check(!GmsPackageTrust.publicGmsChimeraProvider(auth, tr, gms, GMS, false, true, true),
                    "B6: unexported denied on " + auth);
            check(!GmsPackageTrust.publicGmsChimeraProvider(auth, tr, gms, GMS, true, false, true),
                    "B7: permissioned/protected denied on " + auth);
            check(!GmsPackageTrust.publicGmsChimeraProvider(auth, play, gms, GMS, true, true, true),
                    "B8: Triad package excluded from public lane on " + auth);
            check(!GmsPackageTrust.publicGmsChimeraProvider(auth, crossUserTr, gms, GMS, true, true, false),
                    "B9: cross-OH-user caller denied on " + auth);
        }
        // Non-admitted authorities MUST remain strictly denied!
        for (String denied : new String[] {
                "com.google.android.gms.phenotype",
                "com.google.android.gsf.gservices",
                "com.google.settings",
                "com.google.android.gms.auth.accountstate",
                "com.google.android.gms.settings.persistent"}) {
            check(!GmsPackageTrust.isPublicGmsChimeraAuthority(denied), "B10: denied authority " + denied);
            check(!GmsPackageTrust.publicGmsChimeraProvider(denied, tr, gms, GMS, true, true, true),
                    "B11: server-side denies " + denied);
        }

        // =================================================================
        // 3. Fix C: SubscriptionManagerAdapter (0-SIM AOSP 17 ISub contract)
        // =================================================================
        SubscriptionManagerAdapter isub = SubscriptionManagerAdapter.getInstance();
        check(isub != null && isub == SubscriptionManagerAdapter.getInstance(), "C1: singleton getInstance()");
        check(isub.getActiveSubscriptionInfoList(TR, null, false) != null
                && isub.getActiveSubscriptionInfoList(TR, null, false).isEmpty(),
                "C2: getActiveSubscriptionInfoList returns empty non-null list");
        check(isub.getAllSubInfoList(TR, null).isEmpty(), "C3: getAllSubInfoList empty");
        check(isub.getAvailableSubscriptionInfoList(TR, null).isEmpty(), "C4: getAvailableSubscriptionInfoList empty");
        check(isub.getAccessibleSubscriptionInfoList(TR).isEmpty(), "C5: getAccessibleSubscriptionInfoList empty");
        check(isub.getOpportunisticSubscriptions(TR, null).isEmpty(), "C6: getOpportunisticSubscriptions empty");
        check(isub.getSubscriptionsInGroup(new ParcelUuid(), TR, null).isEmpty(), "C7: getSubscriptionsInGroup empty");
        check(isub.getSubscriptionInfoListAssociatedWithUser(new UserHandle()).isEmpty(),
                "C8: getSubscriptionInfoListAssociatedWithUser empty");
        check(isub.getActiveSubIdList(true) != null && isub.getActiveSubIdList(true).length == 0,
                "C9: getActiveSubIdList empty int[0]");
        check(isub.getActiveSubInfoCount(TR, null, false) == 0 && isub.getActiveSubInfoCountMax() == 0,
                "C10: active sub counts == 0");
        check(isub.getDefaultSubId() == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getDefaultSubIdAsUser(0) == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getDefaultDataSubId() == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getDefaultVoiceSubId() == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getDefaultSmsSubId() == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getActiveDataSubscriptionId() == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getPreferredDataSubscriptionId() == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getEnabledSubscriptionId(0) == SubscriptionManager.INVALID_SUBSCRIPTION_ID
                && isub.getSubId(0) == SubscriptionManager.INVALID_SUBSCRIPTION_ID,
                "C11: all default/active sub IDs return INVALID_SUBSCRIPTION_ID (-1)");
        check(isub.getPhoneId(1) == SubscriptionManager.INVALID_PHONE_INDEX
                && isub.getSlotIndex(1) == SubscriptionManager.INVALID_SIM_SLOT_INDEX,
                "C12: phoneId and slotIndex return -1");
        check("".equals(isub.getPhoneNumber(1, 0, TR, null))
                && "".equals(isub.getPhoneNumberFromFirstAvailableSource(1, TR, null))
                && "".equals(isub.getLastKnownPhoneNumberFromFirstAvailableSource(1, TR, null)),
                "C13: phone number lookups return empty string");
        check(!isub.isActiveSubId(1, TR, null) && !isub.isSubscriptionEnabled(1)
                && !isub.canDisablePhysicalSubscription()
                && !isub.isSubscriptionAssociatedWithCallingUser(1, TR, null),
                "C14: boolean queries return false");
        check(isub.getActiveSubscriptionInfo(1, TR, null) == null
                && isub.getActiveSubscriptionInfoForIccId("8901", TR, null) == null
                && isub.getActiveSubscriptionInfoForSimSlotIndex(0, TR, null) == null
                && isub.getSubscriptionProperty(1, "k", TR, null) == null
                && isub.getEnrollableSubscriptionPlans(1, TR).length == 0,
                "C15: per-sub lookups return null / empty plans");
        expectSecurity(() -> isub.setDefaultDataSubId(1), "C16: setDefaultDataSubId denied");
        expectSecurity(() -> isub.setDefaultVoiceSubId(1), "C17: setDefaultVoiceSubId denied");
        expectSecurity(() -> isub.setDefaultSmsSubId(1), "C18: setDefaultSmsSubId denied");
        expectSecurity(() -> isub.addSubInfo("id", "name", 0, 0), "C19: addSubInfo denied");
        expectSecurity(() -> isub.removeSubInfo("id", 0), "C20: removeSubInfo denied");
        expectSecurity(() -> isub.getAllPlatformManagedPinsForBackup(), "C21: backup pins denied");
        expectSecurity(() -> isub.restoreAllSimSpecificSettingsFromBackup(new byte[0]), "C22: restore denied");

        System.out.println("passed=" + passed + " failed=0");
    }
}
""",
}


def static_source_checks(sources):
    fails = []
    cp = sources[CP_BRIDGE]
    hook = 'Bundle configReply = SettingsConfigBridge.call(method, extras,'
    if hook not in cp or 'if (configReply != null) return configReply;' not in cp:
        fails.append("FAIL ContentProviderBridge missing SettingsConfigBridge.call dispatch")
    # Ensure SettingsConfigBridge dispatch sits before nativeCall
    if hook in cp and cp.index(hook) > cp.index("return nativeCall(mNativeHandle"):
        fails.append("FAIL SettingsConfigBridge.call must run before nativeCall()")
    sm = sources[OH_SM]
    if 'case "isub":\n                return getAdapterBinder("adapter.telephony.SubscriptionManagerAdapter");' not in sm:
        fails.append('FAIL OHServiceManager missing "isub" -> adapter.telephony.SubscriptionManagerAdapter route')
    return fails


def run_once(jdk, sources):
    fails = static_source_checks(sources)
    if fails:
        return False, "\n".join(fails)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {
            **FIXTURES,
            "adapter/contentprovider/SettingsConfigBridge.java": sources[CONFIG_BRIDGE],
            "adapter/contentprovider/SettingsGenerationRegistry.java": sources[GEN_REG],
            "adapter/packagemanager/GmsPackageTrust.java": sources[TRUST],
            "adapter/packagemanager/BmsInstallationIdentity.java": sources[IDENTITY],
            "adapter/telephony/SubscriptionManagerAdapter.java": sources[ISUB_ADAPTER],
        }
        for rel, text in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        out = root / "classes"
        out.mkdir()
        cp_cmd = [str(jdk / "javac"), "-nowarn", "-d", str(out)] + [str(p) for p in root.rglob("*.java")]
        comp = subprocess.run(cp_cmd, capture_output=True, text=True)
        if comp.returncode != 0:
            return False, "COMPILE_FAIL:\n" + comp.stdout + comp.stderr
        res = subprocess.run([str(jdk / "java"), "-cp", str(out), "adapter.contentprovider.R5uProbe"],
                             capture_output=True, text=True)
        if res.returncode != 0:
            return False, (res.stdout + res.stderr).strip()
        return True, res.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    sources = {p: (ROOT / p).read_text() for p in (CONFIG_BRIDGE, CP_BRIDGE, GEN_REG, TRUST, IDENTITY, ISUB_ADAPTER, OH_SM)}

    if args.selftest_mutations and mutanchors is not None and mutanchors.only():
        for name, target, old, _ in MUTANTS:
            mutanchors.check(name, sources[target], old)
        mutanchors.done(len(MUTANTS))

    jdk = hostreq.jdk_bin("host_r5u_settings_config_gms_providers_isub_test.py")
    ok, out = run_once(jdk, sources)
    print(out)
    if not ok:
        print("host_r5u_settings_config_gms_providers_isub_test: FAIL")
        return 1

    if args.selftest_mutations:
        killed = 0
        for name, target, old, new in MUTANTS:
            if sources[target].count(old) != 1:
                print(f"MUTATION BADPAT {name} (count={sources[target].count(old)})")
                continue
            mut = dict(sources)
            mut[target] = sources[target].replace(old, new, 1)
            m_ok, m_out = run_once(jdk, mut)
            if not m_ok and "COMPILE_FAIL" not in m_out:
                killed += 1
                print(f"MUTATION KILLED {name}")
            else:
                print(f"MUTATION SURVIVED {name}: {m_out[:200]}")
        print(f"mutations: {killed}/{len(MUTANTS)} killed")
        if killed != len(MUTANTS):
            return 1

    print("host_r5u_settings_config_gms_providers_isub_test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
