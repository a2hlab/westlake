#!/usr/bin/env python3
"""Host test of the software AndroidKeyStore (adapter.keystore, R-ADP-068).

The provider (SoftwareAndroidKeyStore), the per-app store (SoftwareKeyStore), the file and its lock (KeyStoreFile)
and the self-signed certificate builder (SelfSignedCertificate) are compiled with host stand-ins for the AOSP 17
classes they use (KeyGenParameterSpec, KeyProtection, KeyInfo, KeyProperties, StrongBoxUnavailableException,
android.security.KeyStoreException, KeymasterDefs, KeyPairGeneratorSpec, AndroidKeyStoreLoadStoreParameter,
AdapterLog), and driven through the real JCA API of the host JDK -- KeyStore.getInstance("AndroidKeyStore"),
KeyGenerator / KeyPairGenerator / SecretKeyFactory / KeyFactory(..., "AndroidKeyStore"), and the platform Cipher /
Signature / Mac / KeyAgreement on the keys:

  - installation in place of AOSP's keystore2 provider pair (same positions, idempotent) and the
    AndroidKeyStoreBCWorkaround mirror;
  - per algorithm (AES/GCM, AES/CBC, AES/ECB, HMAC SHA-1..512, RSA, EC P-256/384/521): generate, store, reload, use,
    delete, and AOSP's refusals with AOSP's texts; the self-signed certificate (subject, serial, validity, v3,
    signature, defaults, GeneralizedTime after 2049); the legacy KeyPairGeneratorSpec;
  - persistence across "processes" (new store objects on the same directory), two live stores seeing each other;
  - an androidx.security MasterKey / Tink AndroidKeystoreKmsClient / EncryptedSharedPreferences-style flow;
  - KeyInfo: software (isInsideSecureHardware false, SECURITY_LEVEL_SOFTWARE, auth not hardware-enforced) for every
    key, with the recorded authorizations; [PARTIAL] lines logged once;
  - attestation challenge -> ProviderException(KeyStoreException -74), StrongBox -> StrongBoxUnavailableException,
    nothing stored, nothing made up;
  - KeyStore API semantics (imports with KeyProtection, legacy imports, trusted certificates, load / store);
  - corrupt-file recovery (bit flips, truncation, bad magic, garbage, bad count under a valid checksum): moved aside
    and kept, never half-read; owner-only modes, the temp / rename / fsync sequence, failed writes change nothing;
  - the lock: in-process mutex by canonical path first, bounded on a virtual clock, refused rather than written
    unlocked; four threads, and three JVMs writing at once (no lost update); another process holding the lock.

Source audits: AndroidKeyStoreInstaller (android.system.Os modes and calls, the store under no_backup), the bind
hook in AppSchedulerBridge, no hardware claim and no attestation extension anywhere, no blocking FileChannel.lock,
and every member of the host stand-ins against the AOSP 17 source (when $AOSP_ROOT or the workspace tree exists).

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21 (workspace aosp.17.0.0.r1, ~/aosp), else PATH.
Run: python3 tool/tests/host_keystore_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
KS = 'src/framework/app-bridge/keystore/java/'
FILE = KS + 'KeyStoreFile.java'
STORE = KS + 'SoftwareKeyStore.java'
CERT = KS + 'SelfSignedCertificate.java'
PROV = KS + 'SoftwareAndroidKeyStore.java'
INST = KS + 'AndroidKeyStoreInstaller.java'
ASB = 'src/framework/app-bridge/activity/java/AppSchedulerBridge.java'
ADAPTER_LOG = 'src/framework/app-bridge/core/java/AdapterLog.java'
COMPILED = (FILE, STORE, CERT, PROV)
AOSP_CANDIDATES = [os.environ.get('AOSP_ROOT', ''), '~/aosp',
                   str(Path.home() / 'aosp')]


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    for base in AOSP_CANDIDATES[1:]:
        for host in ('darwin-arm64', 'linux-x86', 'darwin-x86'):
            p = Path(base) / 'prebuilts/jdk/jdk21' / host / 'bin'
            if (p / 'javac').exists():
                return p
    return Path(shutil.which('javac') or 'javac').parent


def aosp_base():
    for base in AOSP_CANDIDATES:
        if base and (Path(base) / 'frameworks/base/keystore/java/android/security/keystore/KeyInfo.java').exists():
            return Path(base) / 'frameworks/base'
    return None


# ---- host stand-ins for the AOSP 17 classes (constants, constructor order and defaults as AOSP 17) ----
FAKES = {}

FAKES['android/security/keystore/KeyProperties.java'] = r'''
package android.security.keystore;
public abstract class KeyProperties {
    public static final int AUTH_DEVICE_CREDENTIAL = 1 << 0;
    public static final int AUTH_BIOMETRIC_STRONG = 1 << 1;
    public static final int PURPOSE_ENCRYPT = 1 << 0;
    public static final int PURPOSE_DECRYPT = 1 << 1;
    public static final int PURPOSE_SIGN = 1 << 2;
    public static final int PURPOSE_VERIFY = 1 << 3;
    public static final int PURPOSE_WRAP_KEY = 1 << 5;
    public static final int PURPOSE_AGREE_KEY = 1 << 6;
    public static final int PURPOSE_ATTEST_KEY = 1 << 7;
    public static final String KEY_ALGORITHM_RSA = "RSA";
    public static final String KEY_ALGORITHM_EC = "EC";
    public static final String KEY_ALGORITHM_AES = "AES";
    public static final String KEY_ALGORITHM_HMAC_SHA1 = "HmacSHA1";
    public static final String KEY_ALGORITHM_HMAC_SHA224 = "HmacSHA224";
    public static final String KEY_ALGORITHM_HMAC_SHA256 = "HmacSHA256";
    public static final String KEY_ALGORITHM_HMAC_SHA384 = "HmacSHA384";
    public static final String KEY_ALGORITHM_HMAC_SHA512 = "HmacSHA512";
    public static final String BLOCK_MODE_ECB = "ECB";
    public static final String BLOCK_MODE_CBC = "CBC";
    public static final String BLOCK_MODE_CTR = "CTR";
    public static final String BLOCK_MODE_GCM = "GCM";
    public static final String ENCRYPTION_PADDING_NONE = "NoPadding";
    public static final String ENCRYPTION_PADDING_PKCS7 = "PKCS7Padding";
    public static final String ENCRYPTION_PADDING_RSA_PKCS1 = "PKCS1Padding";
    public static final String ENCRYPTION_PADDING_RSA_OAEP = "OAEPPadding";
    public static final String SIGNATURE_PADDING_RSA_PKCS1 = "PKCS1";
    public static final String SIGNATURE_PADDING_RSA_PSS = "PSS";
    public static final String DIGEST_NONE = "NONE";
    public static final String DIGEST_MD5 = "MD5";
    public static final String DIGEST_SHA1 = "SHA-1";
    public static final String DIGEST_SHA224 = "SHA-224";
    public static final String DIGEST_SHA256 = "SHA-256";
    public static final String DIGEST_SHA384 = "SHA-384";
    public static final String DIGEST_SHA512 = "SHA-512";
    public static final int ORIGIN_GENERATED = 1 << 0;
    public static final int ORIGIN_IMPORTED = 1 << 1;
    public static final int ORIGIN_UNKNOWN = 1 << 2;
    public static final int SECURITY_LEVEL_UNKNOWN = -2;
    public static final int SECURITY_LEVEL_UNKNOWN_SECURE = -1;
    public static final int SECURITY_LEVEL_SOFTWARE = 0;
    public static final int SECURITY_LEVEL_TRUSTED_ENVIRONMENT = 1;
    public static final int SECURITY_LEVEL_STRONGBOX = 2;
    public static final int NAMESPACE_APPLICATION = -1;
    public static final int NAMESPACE_WIFI = 102;
    public static final int UNRESTRICTED_USAGE_COUNT = -1;
}
'''

FAKES['android/security/keystore/KeyGenParameterSpec.java'] = r'''
package android.security.keystore;
import java.math.BigInteger;
import java.security.spec.AlgorithmParameterSpec;
import java.util.Date;
import javax.security.auth.x500.X500Principal;
public final class KeyGenParameterSpec implements AlgorithmParameterSpec {
    private static final X500Principal DEFAULT_SELF_SIGNED_CERT_SUBJECT = new X500Principal("CN=Fake");
    private static final X500Principal DEFAULT_ATTESTATION_CERT_SUBJECT = new X500Principal("CN=Android Keystore Key");
    private static final BigInteger DEFAULT_CERT_SERIAL_NUMBER = new BigInteger("1");
    private static final Date DEFAULT_CERT_NOT_BEFORE = new Date(0L);
    private static final Date DEFAULT_CERT_NOT_AFTER = new Date(2461449600000L);
    private Builder b;
    private KeyGenParameterSpec(Builder b) { this.b = b; }
    public String getKeystoreAlias() { return b.alias; }
    public int getNamespace() { return KeyProperties.NAMESPACE_APPLICATION; }
    public int getKeySize() { return b.keySize; }
    public AlgorithmParameterSpec getAlgorithmParameterSpec() { return b.spec; }
    public X500Principal getCertificateSubject() { return b.subject != null ? b.subject : b.challenge == null ? DEFAULT_SELF_SIGNED_CERT_SUBJECT : DEFAULT_ATTESTATION_CERT_SUBJECT; }
    public BigInteger getCertificateSerialNumber() { return b.serial != null ? b.serial : DEFAULT_CERT_SERIAL_NUMBER; }
    public Date getCertificateNotBefore() { return b.notBefore != null ? b.notBefore : DEFAULT_CERT_NOT_BEFORE; }
    public Date getCertificateNotAfter() { return b.notAfter != null ? b.notAfter : DEFAULT_CERT_NOT_AFTER; }
    public Date getKeyValidityStart() { return b.start; }
    public Date getKeyValidityForConsumptionEnd() { return b.consumptionEnd; }
    public Date getKeyValidityForOriginationEnd() { return b.originationEnd; }
    public int getPurposes() { return b.purposes; }
    public String[] getDigests() { if (b.digests == null) throw new IllegalStateException("Digests not specified"); return b.digests.clone(); }
    public boolean isDigestsSpecified() { return b.digests != null; }
    public String[] getEncryptionPaddings() { return b.encryptionPaddings.clone(); }
    public String[] getSignaturePaddings() { return b.signaturePaddings.clone(); }
    public String[] getBlockModes() { return b.blockModes.clone(); }
    public boolean isRandomizedEncryptionRequired() { return b.randomized; }
    public boolean isUserAuthenticationRequired() { return b.userAuth; }
    public boolean isUserConfirmationRequired() { return b.userConfirmation; }
    public int getUserAuthenticationValidityDurationSeconds() { return b.authSeconds; }
    public int getUserAuthenticationType() { return b.authType; }
    public boolean isUserPresenceRequired() { return b.userPresence; }
    public byte[] getAttestationChallenge() { return b.challenge == null ? null : b.challenge.clone(); }
    public boolean isUserAuthenticationValidWhileOnBody() { return b.onBody; }
    public boolean isInvalidatedByBiometricEnrollment() { return b.invalidated; }
    public boolean isStrongBoxBacked() { return b.strongBox; }
    public boolean isUnlockedDeviceRequired() { return b.unlocked; }
    public int getMaxUsageCount() { return b.maxUsage; }
    public String getAttestKeyAlias() { return b.attestKeyAlias; }
    public static final class Builder {
        String alias; int purposes; int keySize = -1; AlgorithmParameterSpec spec;
        X500Principal subject; BigInteger serial; Date notBefore, notAfter, start, originationEnd, consumptionEnd;
        String[] digests; String[] encryptionPaddings = new String[0], signaturePaddings = new String[0], blockModes = new String[0];
        boolean randomized = true, userAuth, userConfirmation, userPresence, onBody, invalidated = true, strongBox, unlocked;
        int authSeconds = 0, authType = KeyProperties.AUTH_BIOMETRIC_STRONG, maxUsage = KeyProperties.UNRESTRICTED_USAGE_COUNT;
        byte[] challenge; String attestKeyAlias;
        public Builder(String keystoreAlias, int purposes) {
            if (keystoreAlias == null) throw new NullPointerException("keystoreAlias == null");
            if (keystoreAlias.isEmpty()) throw new IllegalArgumentException("keystoreAlias must not be empty");
            this.alias = keystoreAlias; this.purposes = purposes;
        }
        public Builder setKeySize(int v) { if (v < 0) throw new IllegalArgumentException("keySize < 0"); keySize = v; return this; }
        public Builder setAlgorithmParameterSpec(AlgorithmParameterSpec v) { if (v == null) throw new NullPointerException("spec == null"); spec = v; return this; }
        public Builder setCertificateSubject(X500Principal v) { if (v == null) throw new NullPointerException("subject == null"); subject = v; return this; }
        public Builder setCertificateSerialNumber(BigInteger v) { if (v == null) throw new NullPointerException("serialNumber == null"); serial = v; return this; }
        public Builder setCertificateNotBefore(Date v) { if (v == null) throw new NullPointerException("date == null"); notBefore = v; return this; }
        public Builder setCertificateNotAfter(Date v) { if (v == null) throw new NullPointerException("date == null"); notAfter = v; return this; }
        public Builder setKeyValidityStart(Date v) { start = v; return this; }
        public Builder setKeyValidityEnd(Date v) { originationEnd = v; consumptionEnd = v; return this; }
        public Builder setKeyValidityForOriginationEnd(Date v) { originationEnd = v; return this; }
        public Builder setKeyValidityForConsumptionEnd(Date v) { consumptionEnd = v; return this; }
        public Builder setDigests(String... v) { digests = v.clone(); return this; }
        public Builder setEncryptionPaddings(String... v) { encryptionPaddings = v.clone(); return this; }
        public Builder setSignaturePaddings(String... v) { signaturePaddings = v.clone(); return this; }
        public Builder setBlockModes(String... v) { blockModes = v.clone(); return this; }
        public Builder setRandomizedEncryptionRequired(boolean v) { randomized = v; return this; }
        public Builder setUserAuthenticationRequired(boolean v) { userAuth = v; return this; }
        public Builder setUserConfirmationRequired(boolean v) { userConfirmation = v; return this; }
        public Builder setUserAuthenticationValidityDurationSeconds(int v) { authSeconds = v; return this; }
        public Builder setUserAuthenticationParameters(int timeout, int type) { authSeconds = timeout; authType = type; return this; }
        public Builder setUserPresenceRequired(boolean v) { userPresence = v; return this; }
        public Builder setAttestationChallenge(byte[] v) { challenge = v; return this; }
        public Builder setUserAuthenticationValidWhileOnBody(boolean v) { onBody = v; return this; }
        public Builder setInvalidatedByBiometricEnrollment(boolean v) { invalidated = v; return this; }
        public Builder setIsStrongBoxBacked(boolean v) { strongBox = v; return this; }
        public Builder setUnlockedDeviceRequired(boolean v) { unlocked = v; return this; }
        public Builder setMaxUsageCount(int v) { maxUsage = v; return this; }
        public Builder setAttestKeyAlias(String v) { attestKeyAlias = v; return this; }
        public KeyGenParameterSpec build() { return new KeyGenParameterSpec(this); }
    }
}
'''

FAKES['android/security/keystore/KeyProtection.java'] = r'''
package android.security.keystore;
import java.security.KeyStore.ProtectionParameter;
import java.util.Date;
public final class KeyProtection implements ProtectionParameter {
    private final Builder b;
    private KeyProtection(Builder b) { this.b = b; }
    public Date getKeyValidityStart() { return b.start; }
    public Date getKeyValidityForConsumptionEnd() { return b.consumptionEnd; }
    public Date getKeyValidityForOriginationEnd() { return b.originationEnd; }
    public int getPurposes() { return b.purposes; }
    public String[] getEncryptionPaddings() { return b.encryptionPaddings.clone(); }
    public String[] getSignaturePaddings() { return b.signaturePaddings.clone(); }
    public String[] getDigests() { if (b.digests == null) throw new IllegalStateException("Digests not specified"); return b.digests.clone(); }
    public boolean isDigestsSpecified() { return b.digests != null; }
    public String[] getBlockModes() { return b.blockModes.clone(); }
    public boolean isRandomizedEncryptionRequired() { return b.randomized; }
    public boolean isUserAuthenticationRequired() { return b.userAuth; }
    public boolean isUserConfirmationRequired() { return false; }
    public int getUserAuthenticationType() { return b.authType; }
    public int getUserAuthenticationValidityDurationSeconds() { return b.authSeconds; }
    public boolean isUserPresenceRequired() { return false; }
    public boolean isUserAuthenticationValidWhileOnBody() { return false; }
    public boolean isInvalidatedByBiometricEnrollment() { return true; }
    public boolean isUnlockedDeviceRequired() { return false; }
    public boolean isStrongBoxBacked() { return b.strongBox; }
    public int getMaxUsageCount() { return b.maxUsage; }
    public static final class Builder {
        int purposes; Date start, originationEnd, consumptionEnd; String[] digests;
        String[] encryptionPaddings = new String[0], signaturePaddings = new String[0], blockModes = new String[0];
        boolean randomized = true, userAuth, strongBox; int authSeconds = 0, authType = KeyProperties.AUTH_BIOMETRIC_STRONG;
        int maxUsage = KeyProperties.UNRESTRICTED_USAGE_COUNT;
        public Builder(int purposes) { this.purposes = purposes; }
        public Builder setKeyValidityStart(Date v) { start = v; return this; }
        public Builder setKeyValidityEnd(Date v) { originationEnd = v; consumptionEnd = v; return this; }
        public Builder setDigests(String... v) { digests = v.clone(); return this; }
        public Builder setEncryptionPaddings(String... v) { encryptionPaddings = v.clone(); return this; }
        public Builder setSignaturePaddings(String... v) { signaturePaddings = v.clone(); return this; }
        public Builder setBlockModes(String... v) { blockModes = v.clone(); return this; }
        public Builder setRandomizedEncryptionRequired(boolean v) { randomized = v; return this; }
        public Builder setUserAuthenticationRequired(boolean v) { userAuth = v; return this; }
        public Builder setIsStrongBoxBacked(boolean v) { strongBox = v; return this; }
        public Builder setMaxUsageCount(int v) { maxUsage = v; return this; }
        public KeyProtection build() { return new KeyProtection(this); }
    }
}
'''

FAKES['android/security/keystore/KeyInfo.java'] = r'''
package android.security.keystore;
import java.security.spec.KeySpec;
import java.util.Date;
public class KeyInfo implements KeySpec {
    private final String alias; private final boolean insideSecureHardware; private final int origin, keySize;
    private final Date start, originationEnd, consumptionEnd; private final int purposes;
    private final String[] encryptionPaddings, signaturePaddings, digests, blockModes;
    private final boolean userAuth; private final int authSeconds, authType; private final boolean enforcedByHw, onBody,
        unlocked, presence, invalidated, confirmation; private final int securityLevel, remaining;
    public KeyInfo(String keystoreKeyAlias, boolean insideSecureHardware, int origin, int keySize, Date keyValidityStart,
            Date keyValidityForOriginationEnd, Date keyValidityForConsumptionEnd, int purposes, String[] encryptionPaddings,
            String[] signaturePaddings, String[] digests, String[] blockModes, boolean userAuthenticationRequired,
            int userAuthenticationValidityDurationSeconds, int userAuthenticationType,
            boolean userAuthenticationRequirementEnforcedBySecureHardware, boolean userAuthenticationValidWhileOnBody,
            boolean unlockedDeviceRequired, boolean trustedUserPresenceRequired, boolean invalidatedByBiometricEnrollment,
            boolean userConfirmationRequired, int securityLevel, int remainingUsageCount) {
        alias = keystoreKeyAlias; this.insideSecureHardware = insideSecureHardware; this.origin = origin; this.keySize = keySize;
        start = keyValidityStart; originationEnd = keyValidityForOriginationEnd; consumptionEnd = keyValidityForConsumptionEnd;
        this.purposes = purposes; this.encryptionPaddings = encryptionPaddings; this.signaturePaddings = signaturePaddings;
        this.digests = digests; this.blockModes = blockModes; userAuth = userAuthenticationRequired;
        authSeconds = userAuthenticationValidityDurationSeconds; authType = userAuthenticationType;
        enforcedByHw = userAuthenticationRequirementEnforcedBySecureHardware; onBody = userAuthenticationValidWhileOnBody;
        unlocked = unlockedDeviceRequired; presence = trustedUserPresenceRequired; invalidated = invalidatedByBiometricEnrollment;
        confirmation = userConfirmationRequired; this.securityLevel = securityLevel; remaining = remainingUsageCount;
    }
    public String getKeystoreAlias() { return alias; }
    public boolean isInsideSecureHardware() { return insideSecureHardware; }
    public int getOrigin() { return origin; }
    public int getKeySize() { return keySize; }
    public Date getKeyValidityStart() { return start; }
    public Date getKeyValidityForConsumptionEnd() { return consumptionEnd; }
    public Date getKeyValidityForOriginationEnd() { return originationEnd; }
    public int getPurposes() { return purposes; }
    public String[] getBlockModes() { return blockModes.clone(); }
    public String[] getEncryptionPaddings() { return encryptionPaddings.clone(); }
    public String[] getSignaturePaddings() { return signaturePaddings.clone(); }
    public String[] getDigests() { return digests.clone(); }
    public boolean isUserAuthenticationRequired() { return userAuth; }
    public boolean isUnlockedDeviceRequired() { return unlocked; }
    public boolean isUserConfirmationRequired() { return confirmation; }
    public int getUserAuthenticationValidityDurationSeconds() { return authSeconds; }
    public int getUserAuthenticationType() { return authType; }
    public boolean isUserAuthenticationRequirementEnforcedBySecureHardware() { return enforcedByHw; }
    public boolean isUserAuthenticationValidWhileOnBody() { return onBody; }
    public boolean isInvalidatedByBiometricEnrollment() { return invalidated; }
    public boolean isTrustedUserPresenceRequired() { return presence; }
    public int getSecurityLevel() { return securityLevel; }
    public int getRemainingUsageCount() { return remaining; }
}
'''

FAKES['android/security/keystore/StrongBoxUnavailableException.java'] = r'''
package android.security.keystore;
import java.security.ProviderException;
public class StrongBoxUnavailableException extends ProviderException {
    public StrongBoxUnavailableException() { super(); }
    public StrongBoxUnavailableException(String message) {
        super(message, new android.security.KeyStoreException(android.security.keymaster.KeymasterDefs.KM_ERROR_HARDWARE_TYPE_UNAVAILABLE, "No StrongBox available"));
    }
    public StrongBoxUnavailableException(String message, Throwable cause) { super(message, cause); }
    public StrongBoxUnavailableException(Throwable cause) { super(cause); }
}
'''

FAKES['android/security/KeyStoreException.java'] = r'''
package android.security;
public class KeyStoreException extends Exception {
    private final int mErrorCode;
    public KeyStoreException(int errorCode, String message) { super(message); mErrorCode = errorCode; }
    public int getErrorCode() { return mErrorCode; }
}
'''

FAKES['android/security/keymaster/KeymasterDefs.java'] = r'''
package android.security.keymaster;
public final class KeymasterDefs {
    public static final int KM_ERROR_HARDWARE_TYPE_UNAVAILABLE = -68;
    public static final int KM_ERROR_ATTESTATION_KEYS_NOT_PROVISIONED = -74;
}
'''

FAKES['android/security/KeyPairGeneratorSpec.java'] = r'''
package android.security;
import java.math.BigInteger;
import java.security.spec.AlgorithmParameterSpec;
import java.util.Date;
import javax.security.auth.x500.X500Principal;
@Deprecated
public final class KeyPairGeneratorSpec implements AlgorithmParameterSpec {
    private final String alias, type; private final int size; private final AlgorithmParameterSpec spec;
    private final X500Principal subject; private final BigInteger serial; private final Date start, end;
    /** Host stand-in: AOSP's constructor also takes the Context first. */
    public KeyPairGeneratorSpec(String alias, String keyType, int keySize, AlgorithmParameterSpec spec,
            X500Principal subjectDN, BigInteger serialNumber, Date startDate, Date endDate) {
        this.alias = alias; type = keyType; size = keySize; this.spec = spec; subject = subjectDN; serial = serialNumber;
        start = startDate; end = endDate;
    }
    public String getKeystoreAlias() { return alias; }
    public String getKeyType() { return type; }
    public int getKeySize() { return size; }
    public AlgorithmParameterSpec getAlgorithmParameterSpec() { return spec; }
    public X500Principal getSubjectDN() { return subject; }
    public BigInteger getSerialNumber() { return serial; }
    public Date getStartDate() { return start; }
    public Date getEndDate() { return end; }
}
'''

FAKES['android/security/keystore2/AndroidKeyStoreLoadStoreParameter.java'] = r'''
package android.security.keystore2;
import java.security.KeyStore;
public class AndroidKeyStoreLoadStoreParameter implements KeyStore.LoadStoreParameter {
    private final int mNamespace;
    public AndroidKeyStoreLoadStoreParameter(int namespace) { mNamespace = namespace; }
    @Override public KeyStore.ProtectionParameter getProtectionParameter() { return null; }
    int getNamespace() { return mNamespace; }
}
'''

FAKES['adapter/core/AdapterLog.java'] = r'''
package adapter.core;
import java.util.ArrayList;
import java.util.List;
/** Host stand-in: records lines instead of writing hilog. */
public final class AdapterLog {
    public static final List<String> LINES = new ArrayList<>();
    private static synchronized void add(String s) { LINES.add(s); }
    public static synchronized int count(String needle) { int c = 0; for (String l : LINES) if (l.contains(needle)) c++; return c; }
    public static void i(String tag, String msg) { add("I " + msg); }
    public static void w(String tag, String msg) { add("W " + msg); }
    public static void w(String tag, String msg, Throwable tr) { add("W " + msg + " " + tr); }
    public static void e(String tag, String msg) { add("E " + msg); }
    public static void e(String tag, String msg, Throwable tr) { add("E " + msg + " " + tr); }
    public static void partial(String tag, String msg) { add("I [PARTIAL] " + msg); }
}
'''

# Which AOSP 17 source file each fake mirrors (relative to frameworks/base), for the API audit.
AOSP_SOURCES = {
    'android/security/keystore/KeyProperties.java': 'keystore/java/android/security/keystore/KeyProperties.java',
    'android/security/keystore/KeyGenParameterSpec.java': 'keystore/java/android/security/keystore/KeyGenParameterSpec.java',
    'android/security/keystore/KeyProtection.java': 'keystore/java/android/security/keystore/KeyProtection.java',
    'android/security/keystore/KeyInfo.java': 'keystore/java/android/security/keystore/KeyInfo.java',
    'android/security/keystore/StrongBoxUnavailableException.java': 'keystore/java/android/security/keystore/StrongBoxUnavailableException.java',
    'android/security/KeyStoreException.java': 'keystore/java/android/security/KeyStoreException.java',
    'android/security/keymaster/KeymasterDefs.java': 'core/java/android/security/keymaster/KeymasterDefs.java',
    'android/security/KeyPairGeneratorSpec.java': 'keystore/java/android/security/KeyPairGeneratorSpec.java',
    'android/security/keystore2/AndroidKeyStoreLoadStoreParameter.java': 'keystore/java/android/security/keystore2/AndroidKeyStoreLoadStoreParameter.java',
}


TEST = r'''
package adapter.keystore;

import android.security.KeyPairGeneratorSpec;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyInfo;
import android.security.keystore.KeyProperties;
import android.security.keystore.KeyProtection;
import android.security.keystore.StrongBoxUnavailableException;

import adapter.core.AdapterLog;

import java.io.*;
import java.math.BigInteger;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.*;
import java.security.cert.Certificate;
import java.security.cert.X509Certificate;
import java.security.interfaces.ECPrivateKey;
import java.security.interfaces.RSAPrivateCrtKey;
import java.security.spec.*;
import java.util.*;
import java.util.concurrent.*;
import javax.crypto.*;
import javax.crypto.spec.*;
import javax.security.auth.x500.X500Principal;

/** Host test of the software AndroidKeyStore (R-ADP-068): provider, store on disk, locks, KeyInfo. */
public class KeyStoreHostTest {
    static int n = 0, fails = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { Object run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Throwable e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }
    static Throwable thrownT(Body b) {
        try { b.run(); return null; } catch (Throwable e) { return e; }
    }

    // ---- host Ops: the semantics AndroidKeyStoreInstaller.OPS gives on the device, on POSIX file modes ----
    static final Set<PosixFilePermission> DIR_MODE = PosixFilePermissions.fromString("rwx------");
    static final Set<PosixFilePermission> FILE_MODE = PosixFilePermissions.fromString("rw-------");
    static class HostOps implements KeyStoreFile.Ops {
        final List<String> log = Collections.synchronizedList(new ArrayList<>());
        final List<String> seq = Collections.synchronizedList(new ArrayList<>());
        volatile boolean renameFails, writeFails; volatile Runnable afterRename; volatile String failRenameTo;
        public void ensureOwnerOnlyDir(File dir) throws IOException {
            if (!dir.isDirectory()) {
                try { Files.createDirectory(dir.toPath(), PosixFilePermissions.asFileAttribute(DIR_MODE)); }
                catch (FileAlreadyExistsException e) { /* raced */ }
            }
            Files.setPosixFilePermissions(dir.toPath(), DIR_MODE);
        }
        public OutputStream createOwnerOnly(File f) throws IOException {
            seq.add("create " + f.getName());
            Files.createFile(f.toPath(), PosixFilePermissions.asFileAttribute(FILE_MODE));   // O_EXCL
            if (writeFails) return new FileOutputStream(f) { public void write(byte[] b) throws IOException { throw new IOException("ENOSPC"); } };
            return new FileOutputStream(f);
        }
        public void chmodOwnerOnly(File f) throws IOException { seq.add("chmod " + f.getName()); Files.setPosixFilePermissions(f.toPath(), FILE_MODE); }
        public void rename(File from, File to) throws IOException {
            seq.add("rename " + from.getName() + " -> " + to.getName());
            if (renameFails || (failRenameTo != null && to.getName().contains(failRenameTo))) throw new IOException("rename failed: EIO");
            Files.move(from.toPath(), to.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            if (afterRename != null) afterRename.run();
        }
        public void fsyncDir(File dir) { seq.add("fsync " + dir.getName()); }
        public int pid() { return (int) ProcessHandle.current().pid(); }
        public void warn(String m) { log.add("W " + m); }
        public void error(String m) { log.add("E " + m); }
        int count(String s) { int c = 0; synchronized (log) { for (String l : log) if (l.contains(s)) c++; } return c; }
    }
    static final SoftwareKeyStore.Log LOG = new SoftwareKeyStore.Log() {
        public void warn(String m) { AdapterLog.w("t", m); }
        public void error(String m) { AdapterLog.e("t", m); }
    };

    static File fresh(String name) throws IOException {
        File d = Files.createTempDirectory("ks-" + name).toFile(); d.deleteOnExit(); return d;
    }
    /** <base>/no_backup/oh_keystore; no_backup exists (AndroidKeyStoreInstaller makes it), oh_keystore not yet. */
    static File ksDir(File base) { File nb = new File(base, "no_backup"); nb.mkdirs(); return new File(nb, "oh_keystore"); }

    /** A "process": a store on {@code dir}, installed as this JVM's AndroidKeyStore. */
    static SoftwareKeyStore process(File dir, HostOps ops) {
        new File(dir.getParentFile(), "").mkdirs();
        SoftwareKeyStore s = new SoftwareKeyStore(new KeyStoreFile(dir, ops), LOG);
        SoftwareAndroidKeyStore.install(s);
        return s;
    }
    static KeyStore ks() throws Exception { KeyStore k = KeyStore.getInstance("AndroidKeyStore"); k.load(null); return k; }

    static KeyGenParameterSpec.Builder spec(String alias, int purposes) { return new KeyGenParameterSpec.Builder(alias, purposes); }
    static final int ED = KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT;
    static final int SV = KeyProperties.PURPOSE_SIGN | KeyProperties.PURPOSE_VERIFY;

    static SecretKey aes(String alias, int bits, String block, String pad) throws Exception {
        KeyGenerator g = KeyGenerator.getInstance("AES", "AndroidKeyStore");
        g.init(spec(alias, ED).setKeySize(bits).setBlockModes(block).setEncryptionPaddings(pad).build());
        return g.generateKey();
    }
    static KeyPair pair(String alg, KeyGenParameterSpec s) throws Exception {
        KeyPairGenerator g = KeyPairGenerator.getInstance(alg, "AndroidKeyStore");
        g.initialize(s);
        return g.generateKeyPair();
    }
    static byte[] gcmRoundTrip(Key enc, Key dec) throws Exception {
        byte[] msg = "hello keystore".getBytes("UTF-8");
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, enc);
        byte[] iv = c.getIV();
        byte[] ct = c.doFinal(msg);
        Cipher d = Cipher.getInstance("AES/GCM/NoPadding");
        d.init(Cipher.DECRYPT_MODE, dec, new GCMParameterSpec(128, iv));
        return d.doFinal(ct);
    }
    static boolean signVerify(String alg, PrivateKey priv, PublicKey pub) throws Exception {
        Signature s = Signature.getInstance(alg);
        s.initSign(priv); s.update(new byte[] {1, 2, 3});
        byte[] sig = s.sign();
        Signature v = Signature.getInstance(alg);
        v.initVerify(pub); v.update(new byte[] {1, 2, 3});
        return v.verify(sig);
    }

    public static void main(String[] a) throws Exception {
        if (a.length > 0 && a[0].equals("writer")) { writer(new File(a[1]), a[2], Integer.parseInt(a[3]), new File(a[4])); return; }
        if (a.length > 0 && a[0].equals("hold")) { hold(new File(a[1])); return; }
        provider();
        perAlgorithm();
        persistence();
        encryptedPrefsFlow();
        keyInfo();
        attestationAndStrongBox();
        keyStoreApi();
        aliasesAndReadBack();
        keyMaterial();
        reviewNits();
        corruptRecovery();
        fileModesAndWrites();
        lockDiscipline();
        virtualClock();
        inProcessWriters();
        twoJvmWriters();
        crossProcessLockRefusal();
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }

    // ---- provider installation ----------------------------------------------------------------------------
    static final class FakeAospKeyStore extends Provider { FakeAospKeyStore() { super("AndroidKeyStore", 1.0, "keystore2 stand-in"); put("KeyStore.AndroidKeyStore", "x.Spi"); } }
    static final class FakeAospWorkaround extends Provider { FakeAospWorkaround() { super("AndroidKeyStoreBCWorkaround", 1.0, "keystore2 stand-in"); put("Cipher.AES/GCM/NoPadding", "x.Cipher"); } }

    static void provider() throws Exception {
        // AOSP's pair as the zygote leaves it: the workaround high (above BC), AndroidKeyStore last
        Security.insertProviderAt(new FakeAospWorkaround(), 2);
        Security.insertProviderAt(new FakeAospKeyStore(), 4);   // not last: a provider added later sits after it
        int ks0 = SoftwareAndroidKeyStore.position("AndroidKeyStore"), wa0 = SoftwareAndroidKeyStore.position("AndroidKeyStoreBCWorkaround");
        int count0 = Security.getProviders().length;
        File base = fresh("install");
        String note = SoftwareAndroidKeyStore.install(new SoftwareKeyStore(new KeyStoreFile(ksDir(base), new HostOps()), LOG));
        check(Security.getProvider("AndroidKeyStore") instanceof SoftwareAndroidKeyStore, "install: AOSP's AndroidKeyStore replaced by the software provider");
        check(Security.getProvider("AndroidKeyStoreBCWorkaround") instanceof SoftwareAndroidKeyStore.BCWorkaround, "install: AOSP's BCWorkaround replaced by the mirror");
        eq(SoftwareAndroidKeyStore.position("AndroidKeyStore"), ks0, "install: AndroidKeyStore keeps AOSP's position");
        eq(SoftwareAndroidKeyStore.position("AndroidKeyStoreBCWorkaround"), wa0, "install: BCWorkaround keeps AOSP's position");
        eq(Security.getProviders().length, count0, "install: no provider added or lost");
        check(note.contains("replaced") && note.contains("FakeAospKeyStore"), "install: the note names what was replaced (" + note + ")");
        eq(SoftwareAndroidKeyStore.install(new SoftwareKeyStore(null, LOG)), "already installed", "install: idempotent");
        eq(Security.getProviders().length, count0, "install twice: still no provider added");
        Provider m = Security.getProvider("AndroidKeyStoreBCWorkaround");
        check(m.getService("Cipher", "AES/GCM/NoPadding") != null && m.getService("Signature", "SHA256withECDSA") != null
                && m.getService("Mac", "HmacSHA256") != null && m.getService("KeyAgreement", "ECDH") != null, "mirror: Cipher / Signature / Mac / KeyAgreement offered");
        Provider sunEc = Security.getProvider("SunEC");
        check(sunEc == null || sunEc.getService("Signature", "1.2.840.10045.4.3.2") == null || m.getService("Signature", "1.2.840.10045.4.3.2") != null, "mirror: the sources' aliases too (SHA256withECDSA OID)");
        check(m.getService("KeyGenerator", "AES") == null && m.getService("KeyStore", "AndroidKeyStore") == null, "mirror: only the four operation types");
        Provider own = Security.getProvider("AndroidKeyStore");
        for (String t : new String[] {"KeyGenerator.AES", "KeyGenerator.HmacSHA1", "KeyGenerator.HmacSHA224", "KeyGenerator.HmacSHA256", "KeyGenerator.HmacSHA384", "KeyGenerator.HmacSHA512",
                "KeyPairGenerator.EC", "KeyPairGenerator.RSA", "KeyFactory.EC", "KeyFactory.RSA", "SecretKeyFactory.AES", "SecretKeyFactory.HmacSHA256", "KeyStore.AndroidKeyStore"}) {
            String[] p = t.split("\\.", 2);
            check(own.getService(p[0], p[1]) != null, "provider offers " + t);
        }
        check(own.getService("Cipher", "AES/GCM/NoPadding") == null, "provider itself has no Cipher (operations are the platform's, as in AOSP)");
        check(KeyStore.getInstance("AndroidKeyStore").getProvider() instanceof SoftwareAndroidKeyStore, "KeyStore.getInstance(\"AndroidKeyStore\") is the software provider");
        // platform helpers never resolve to our own providers
        check(!SoftwareKeyStore.isOwn(SoftwareKeyStore.platformProvider("KeyPairGenerator", "EC")), "core: KeyPairGenerator EC from a platform provider, not ours");
        check(!SoftwareKeyStore.isOwn(SoftwareKeyStore.platformProvider("KeyFactory", "RSA")), "core: KeyFactory RSA from a platform provider, not ours");
    }

    // ---- per algorithm: generate, store, reload, use, delete ----------------------------------------------
    static void perAlgorithm() throws Exception {
        File base = fresh("algs");
        HostOps ops = new HostOps();
        process(ksDir(base), ops);
        KeyStore k = ks();
        // AES/GCM
        SecretKey g = aes("gcm", 256, KeyProperties.BLOCK_MODE_GCM, KeyProperties.ENCRYPTION_PADDING_NONE);
        check(g instanceof SoftwareKeyStore.KsSecretKey && ((SoftwareKeyStore.KsKey) g).alias().equals("gcm"), "AES: generated key carries its alias");
        eq(g.getEncoded().length, 32, "AES-256: 32 bytes");
        check(k.containsAlias("gcm") && k.isKeyEntry("gcm") && !k.isCertificateEntry("gcm"), "AES: stored as a key entry");
        check(k.getCertificate("gcm") == null && k.getCertificateChain("gcm") == null, "AES: no certificate");
        check(k.getCreationDate("gcm") != null, "AES: creation date");
        Key reloaded = k.getKey("gcm", null);
        eq(new String(gcmRoundTrip(g, reloaded), "UTF-8"), "hello keystore", "AES/GCM: encrypt with the generated key, decrypt with the stored one");
        check(reloaded.equals(g), "AES: getKey returns the same key material");
        // AES/CBC
        SecretKey cbc = aes("cbc", 128, KeyProperties.BLOCK_MODE_CBC, KeyProperties.ENCRYPTION_PADDING_PKCS7);
        Cipher c = Cipher.getInstance("AES/CBC/PKCS5Padding");
        c.init(Cipher.ENCRYPT_MODE, k.getKey("cbc", null));
        byte[] iv = c.getIV(), ct = c.doFinal(new byte[40]);
        Cipher d = Cipher.getInstance("AES/CBC/PKCS5Padding");
        d.init(Cipher.DECRYPT_MODE, cbc, new IvParameterSpec(iv));
        eq(d.doFinal(ct).length, 40, "AES/CBC: round trip");
        eq(cbc.getEncoded().length, 16, "AES-128: 16 bytes");
        eq(aes("d192", 192, "CBC", "PKCS7Padding").getEncoded().length, 24, "AES-192");
        KeyGenerator dg = KeyGenerator.getInstance("AES", "AndroidKeyStore");
        dg.init(spec("dflt", ED).setBlockModes("GCM").build());
        eq(dg.generateKey().getEncoded().length, 16, "AES default size 128 (AOSP AES())");
        // AES errors (AOSP texts)
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("AES", "AndroidKeyStore"); x.init(spec("ecb", ED).setBlockModes("ECB").build()); return null; }),
                "InvalidAlgorithmParameterException: Randomized encryption (IND-CPA) required but may be violated by block mode: ECB. See android.security.keystore.KeyGenParameterSpec documentation.",
                "AES/ECB with randomized encryption: refused (AOSP)");
        KeyGenerator ecb = KeyGenerator.getInstance("AES", "AndroidKeyStore");
        ecb.init(spec("ecb", ED).setBlockModes("ECB").setRandomizedEncryptionRequired(false).build());
        check(ecb.generateKey() != null, "AES/ECB without the randomized requirement: generated");
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("AES", "AndroidKeyStore"); x.init(spec("odd", ED).setKeySize(100).build()); return null; }),
                "InvalidAlgorithmParameterException: Key size must be a multiple of 8: 100", "AES: size not a multiple of 8");
        Throwable big = thrownT(() -> { KeyGenerator x = KeyGenerator.getInstance("AES", "AndroidKeyStore"); x.init(spec("b512", ED).setKeySize(512).build()); return x.generateKey(); });
        check(big instanceof ProviderException && "Keystore key generation failed".equals(big.getMessage()), "AES-512: ProviderException at generate (KeyMint UNSUPPORTED_KEY_SIZE): " + big);
        check(!k.containsAlias("b512"), "AES-512: nothing stored");
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("AES", "AndroidKeyStore"); x.init(128); return null; }),
                "UnsupportedOperationException: Cannot initialize without a android.security.keystore.KeyGenParameterSpec parameter", "KeyGenerator.init(int): refused (AOSP)");
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("AES", "AndroidKeyStore"); return x.generateKey(); }),
                "IllegalStateException: Not initialized", "KeyGenerator without init (AOSP engineGenerateKey)");
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("AES", "AndroidKeyStore"); x.init(new IvParameterSpec(new byte[16])); return null; }),
                "InvalidAlgorithmParameterException: Cannot initialize without a android.security.keystore.KeyGenParameterSpec parameter", "KeyGenerator.init(other spec)");
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("AES", "AndroidKeyStore"); x.init(spec("sp", ED).setSignaturePaddings("PSS").build()); return null; }),
                "InvalidAlgorithmParameterException: Signature paddings not supported for symmetric key algorithms", "AES with signature paddings");
        // HMAC
        KeyGenerator hg = KeyGenerator.getInstance("HmacSHA256", "AndroidKeyStore");
        hg.init(spec("mac", SV).build());
        SecretKey hk = hg.generateKey();
        eq(hk.getEncoded().length, 32, "HmacSHA256: default size = digest size");
        Mac mac = Mac.getInstance("HmacSHA256"); mac.init(k.getKey("mac", null));
        Mac mac2 = Mac.getInstance("HmacSHA256"); mac2.init(hk);
        check(Arrays.equals(mac.doFinal(new byte[] {7}), mac2.doFinal(new byte[] {7})), "HMAC: stored key = generated key");
        KeyGenerator h512 = KeyGenerator.getInstance("HmacSHA512", "AndroidKeyStore");
        h512.init(spec("mac512", SV).setDigests("SHA-512").build());
        eq(h512.generateKey().getEncoded().length, 64, "HmacSHA512: 64 bytes, implied digest accepted");
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("HmacSHA256", "AndroidKeyStore"); x.init(spec("m2", SV).setDigests("SHA-1").build()); return null; }),
                "InvalidAlgorithmParameterException: Unsupported digests specification: [SHA-1]. Only SHA-256 supported for this HMAC key algorithm", "HMAC: other digest refused (AOSP)");
        eq(thrown(() -> { KeyGenerator x = KeyGenerator.getInstance("HmacSHA256", "AndroidKeyStore"); x.init(spec("m3", SV).setKeySize(56).build()); return null; }),
                "InvalidAlgorithmParameterException: HMAC key sizes must be within 64-512 bits, inclusive.", "HMAC: size bound");
        // RSA
        Date nb = new Date(1700000000000L), na = new Date(2000000000000L);
        KeyPair rsa = pair("RSA", spec("rsa", SV | ED).setKeySize(2048).setDigests("SHA-256").setSignaturePaddings("PKCS1")
                .setEncryptionPaddings("PKCS1Padding", "OAEPPadding").setCertificateSubject(new X500Principal("CN=app, O=test"))
                .setCertificateSerialNumber(BigInteger.valueOf(4242)).setCertificateNotBefore(nb).setCertificateNotAfter(na).build());
        check(rsa.getPrivate() instanceof RSAPrivateCrtKey && rsa.getPrivate() instanceof SoftwareKeyStore.KsKey, "RSA: private key is an RSA key carrying its alias");
        X509Certificate rc = (X509Certificate) k.getCertificate("rsa");
        check(rc != null && rc.getPublicKey().equals(rsa.getPublic()), "RSA: certificate carries the public key");
        rc.verify(rsa.getPublic());
        check(true, "RSA: certificate self-signed (verifies with its own key)");
        eq(rc.getSubjectX500Principal(), new X500Principal("CN=app, O=test"), "RSA cert: subject from the spec");
        eq(rc.getIssuerX500Principal(), rc.getSubjectX500Principal(), "RSA cert: issuer = subject");
        eq(rc.getSerialNumber(), BigInteger.valueOf(4242), "RSA cert: serial from the spec");
        eq(rc.getNotBefore().getTime() / 1000, nb.getTime() / 1000, "RSA cert: notBefore");
        eq(rc.getNotAfter().getTime() / 1000, na.getTime() / 1000, "RSA cert: notAfter");
        eq(rc.getVersion(), 3, "RSA cert: X.509 v3");
        eq(rc.getSigAlgName().toUpperCase(Locale.ROOT), "SHA256WITHRSA", "RSA cert: SHA256withRSA");
        eq(((java.security.interfaces.RSAPublicKey) rc.getPublicKey()).getModulus().bitLength(), 2048, "RSA-2048");
        eq(k.getCertificateChain("rsa").length, 1, "RSA: chain of one");
        PrivateKey rp = (PrivateKey) k.getKey("rsa", null);
        check(signVerify("SHA256withRSA", rp, rc.getPublicKey()), "RSA: sign with the stored key, verify with the certificate");
        Cipher re = Cipher.getInstance("RSA/ECB/OAEPWithSHA-256AndMGF1Padding");
        re.init(Cipher.ENCRYPT_MODE, rc.getPublicKey());
        byte[] rct = re.doFinal(new byte[] {9, 9});
        Cipher rd = Cipher.getInstance("RSA/ECB/OAEPWithSHA-256AndMGF1Padding");
        rd.init(Cipher.DECRYPT_MODE, rp);
        check(Arrays.equals(rd.doFinal(rct), new byte[] {9, 9}), "RSA/OAEP: decrypt with the stored key");
        KeyStore.Entry re2 = k.getEntry("rsa", null);
        check(re2 instanceof KeyStore.PrivateKeyEntry && ((KeyStore.PrivateKeyEntry) re2).getCertificate().equals(rc), "RSA: getEntry(alias, null) -> PrivateKeyEntry (no password)");
        eq(k.getCertificateAlias(rc), "rsa", "getCertificateAlias: the key entry");
        KeyPair late = pair("EC", spec("late", SV).setCertificateNotAfter(new Date(4102444800000L)).build());
        eq(((X509Certificate) k.getCertificate("late")).getNotAfter().getTime(), 4102444800000L, "cert notAfter 2100 (GeneralizedTime after 2049)");
        // RSA defaults and errors
        KeyPair r1024 = pair("RSA", spec("r1024", SV).setAlgorithmParameterSpec(new RSAKeyGenParameterSpec(1024, RSAKeyGenParameterSpec.F0)).build());
        X509Certificate dflt = (X509Certificate) k.getCertificate("r1024");
        eq(((java.security.interfaces.RSAPublicKey) dflt.getPublicKey()).getPublicExponent(), BigInteger.valueOf(3), "RSA: public exponent from RSAKeyGenParameterSpec");
        eq(dflt.getSubjectX500Principal(), new X500Principal("CN=Fake"), "cert defaults: subject CN=Fake (KeyGenParameterSpec default)");
        eq(dflt.getSerialNumber(), BigInteger.ONE, "cert defaults: serial 1");
        eq(dflt.getNotBefore().getTime(), 0L, "cert defaults: notBefore 1970-01-01");
        eq(dflt.getNotAfter().getTime(), 2461449600000L, "cert defaults: notAfter 2048-01-01 (GeneralizedTime)");
        eq(thrown(() -> pair("RSA", spec("r9", SV).setKeySize(2048).setAlgorithmParameterSpec(new RSAKeyGenParameterSpec(1024, RSAKeyGenParameterSpec.F4)).build())).startsWith("InvalidAlgorithmParameterException: RSA key size must match"), true, "RSA: size mismatch refused");
        eq(thrown(() -> pair("RSA", spec("r9", SV).setKeySize(256).build())), "InvalidAlgorithmParameterException: RSA key size must be >= 512 and <= 8192: 256", "RSA: size bound");
        eq(thrown(() -> pair("RSA", spec("r9", SV).setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1")).build())), "InvalidAlgorithmParameterException: RSA may only use RSAKeyGenParameterSpec", "RSA: EC spec refused");
        // EC
        KeyPair ec = pair("EC", spec("ec", SV).setDigests("SHA-256").build());
        check(ec.getPrivate() instanceof ECPrivateKey && ec.getPrivate() instanceof SoftwareKeyStore.KsKey, "EC: private key is an EC key carrying its alias");
        X509Certificate ecc = (X509Certificate) k.getCertificate("ec");
        ecc.verify(ec.getPublic());
        check(true, "EC: certificate self-signed");
        eq(ecc.getSigAlgName().toUpperCase(Locale.ROOT), "SHA256WITHECDSA", "EC cert: SHA256withECDSA");
        eq(((java.security.interfaces.ECPublicKey) ecc.getPublicKey()).getParams().getCurve().getField().getFieldSize(), 256, "EC default P-256");
        check(signVerify("SHA256withECDSA", (PrivateKey) k.getKey("ec", null), ecc.getPublicKey()), "EC: sign with the stored key, verify with the certificate");
        KeyPairGenerator other = KeyPairGenerator.getInstance("EC"); other.initialize(new ECGenParameterSpec("secp256r1"));
        KeyPair peer = other.generateKeyPair();
        KeyAgreement ka = KeyAgreement.getInstance("ECDH"); ka.init((PrivateKey) k.getKey("ec", null)); ka.doPhase(peer.getPublic(), true);
        KeyAgreement kb = KeyAgreement.getInstance("ECDH"); kb.init(peer.getPrivate()); kb.doPhase(ec.getPublic(), true);
        check(Arrays.equals(ka.generateSecret(), kb.generateSecret()), "EC: ECDH with the stored key");
        pair("EC", spec("ec384", SV).setAlgorithmParameterSpec(new ECGenParameterSpec("secp384r1")).build());
        eq(((java.security.interfaces.ECPublicKey) k.getCertificate("ec384").getPublicKey()).getParams().getCurve().getField().getFieldSize(), 384, "EC: secp384r1 by name");
        pair("EC", spec("ec521", SV).setKeySize(521).build());
        eq(((java.security.interfaces.ECPublicKey) k.getCertificate("ec521").getPublicKey()).getParams().getCurve().getField().getFieldSize(), 521, "EC: P-521 by size");
        pair("EC", spec("p256", SV).setAlgorithmParameterSpec(new ECGenParameterSpec("P-256")).build());
        check(k.containsAlias("p256"), "EC: AOSP alias P-256 accepted");
        eq(thrown(() -> pair("EC", spec("e9", SV).setKeySize(384).setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1")).build())).startsWith("InvalidAlgorithmParameterException: EC key size must match"), true, "EC: size / curve mismatch refused");
        eq(thrown(() -> pair("EC", spec("e9", SV).setAlgorithmParameterSpec(new ECGenParameterSpec("brainpoolP256r1")).build())).startsWith("InvalidAlgorithmParameterException: Unsupported EC curve name: brainpoolP256r1"), true, "EC: unsupported curve refused");
        eq(thrown(() -> pair("EC", spec("e9", SV).setKeySize(255).build())), "InvalidAlgorithmParameterException: Unsupported EC curve keysize: 255", "EC: unsupported size refused");
        eq(thrown(() -> { KeyPairGenerator x = KeyPairGenerator.getInstance("EC", "AndroidKeyStore"); x.initialize(256); return null; }),
                "IllegalArgumentException: android.security.keystore.KeyGenParameterSpec or android.security.KeyPairGeneratorSpec required to initialize this KeyPairGenerator", "KeyPairGenerator.initialize(int): refused (AOSP)");
        eq(thrown(() -> { KeyPairGenerator x = KeyPairGenerator.getInstance("EC", "AndroidKeyStore"); return x.generateKeyPair(); }), "IllegalStateException: Not initialized", "KeyPairGenerator without initialize");
        eq(thrown(() -> pair("EC", spec("att", KeyProperties.PURPOSE_ATTEST_KEY | KeyProperties.PURPOSE_SIGN).build())), "InvalidAlgorithmParameterException: PURPOSE_ATTEST_KEY may not be specified with any other purposes", "ATTEST_KEY with other purposes refused (AOSP)");
        for (String x : new String[] {"e9", "r9", "att"}) check(!k.containsAlias(x), "refused spec: nothing stored (" + x + ")");
        // the legacy KeyPairGeneratorSpec (westlake follow-up)
        @SuppressWarnings("deprecation") KeyPairGeneratorSpec legacy = new KeyPairGeneratorSpec("legacy", "RSA", 2048, null, new X500Principal("CN=legacy"), BigInteger.TEN, new Date(0), new Date(2000000000000L));
        KeyPairGenerator lg = KeyPairGenerator.getInstance("RSA", "AndroidKeyStore"); lg.initialize(legacy);
        KeyPair lp = lg.generateKeyPair();
        eq(((X509Certificate) k.getCertificate("legacy")).getSubjectX500Principal(), new X500Principal("CN=legacy"), "legacy KeyPairGeneratorSpec: subject");
        check(signVerify("SHA256withRSA", lp.getPrivate(), lp.getPublic()), "legacy KeyPairGeneratorSpec: a working pair");
        @SuppressWarnings("deprecation") KeyPairGeneratorSpec wrongType = new KeyPairGeneratorSpec("lt", "EC", -1, null, new X500Principal("CN=x"), BigInteger.ONE, new Date(0), new Date(1000));
        eq(thrown(() -> { KeyPairGenerator x = KeyPairGenerator.getInstance("RSA", "AndroidKeyStore"); x.initialize(wrongType); return null; }), "InvalidAlgorithmParameterException: Key type EC does not match RSA", "legacy spec: key type must match");
        // delete
        int before = k.size();
        for (String alias : new String[] {"gcm", "cbc", "mac", "rsa", "ec"}) {
            k.deleteEntry(alias);
            check(!k.containsAlias(alias) && k.getKey(alias, null) == null && k.getCertificate(alias) == null, "delete " + alias + ": gone");
        }
        eq(k.size(), before - 5, "delete: size");
        eq(thrown(() -> { k.deleteEntry("never-there"); return null; }), "none", "delete of a missing alias: no error (AOSP KEY_NOT_FOUND ignored)");
        eq(thrown(() -> k.containsAlias(null)), "NullPointerException: alias == null", "containsAlias(null) (AOSP)");
        check(rp.getEncoded() != null, "a deleted entry's key object still works in this process (software key)");
    }

    // ---- persistence: a new process reads the keys back -----------------------------------------------------
    static void persistence() throws Exception {
        File base = fresh("persist");
        File dir = ksDir(base);
        process(dir, new HostOps());
        KeyStore k = ks();
        SecretKey g = aes("p-gcm", 256, "GCM", "NoPadding");
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(Cipher.ENCRYPT_MODE, g);
        byte[] iv = c.getIV(), ct = c.doFinal("persisted".getBytes("UTF-8"));
        KeyPair ec = pair("EC", spec("p-ec", SV).setCertificateSubject(new X500Principal("CN=persist")).build());
        Certificate cert0 = k.getCertificate("p-ec");
        Date created0 = k.getCreationDate("p-gcm");
        k.setCertificateEntry("p-ca", cert0);
        // the "next process": a new store object on the same directory
        process(dir, new HostOps());
        KeyStore k2 = ks();
        eq(new TreeSet<>(Collections.list(k2.aliases())), new TreeSet<>(Arrays.asList("p-ca", "p-ec", "p-gcm")), "reload: same aliases");
        Cipher d = Cipher.getInstance("AES/GCM/NoPadding");
        d.init(Cipher.DECRYPT_MODE, k2.getKey("p-gcm", null), new GCMParameterSpec(128, iv));
        eq(new String(d.doFinal(ct), "UTF-8"), "persisted", "reload: AES key decrypts what the earlier process encrypted");
        eq(k2.getCertificate("p-ec"), cert0, "reload: certificate identical");
        eq(k2.getCreationDate("p-gcm"), created0, "reload: creation date kept");
        check(signVerify("SHA256withECDSA", (PrivateKey) k2.getKey("p-ec", null), ec.getPublic()), "reload: EC key signs for the earlier public key");
        check(k2.isCertificateEntry("p-ca") && !k2.isKeyEntry("p-ca"), "reload: trusted certificate entry");
        KeyInfo info = (KeyInfo) SecretKeyFactory.getInstance("AES", "AndroidKeyStore").getKeySpec((SecretKey) k2.getKey("p-gcm", null), KeyInfo.class);
        eq(Arrays.asList(info.getBlockModes()), Arrays.asList("GCM"), "reload: authorizations kept (block modes)");
        eq(info.getPurposes(), ED, "reload: purposes kept");
        eq(info.getKeySize(), 256, "reload: key size kept");
        // two live stores on one directory (two processes of the app): each sees the other's writes
        SoftwareKeyStore sa = new SoftwareKeyStore(new KeyStoreFile(dir, new HostOps()), LOG);
        SoftwareKeyStore sb = new SoftwareKeyStore(new KeyStoreFile(dir, new HostOps()), LOG);
        check(sa.get("p-gcm") != null && sb.get("p-gcm") != null, "two processes: both read the store");
        sb.put(sb.newSecretEntry("from-b", "AES", new byte[16], new SoftwareKeyStore.Meta()));
        check(sa.get("from-b") != null, "two processes: A sees B's new key without restarting");
        sa.delete("from-b");
        check(sb.get("from-b") == null, "two processes: B sees A's delete");
        sa.put(sa.newSecretEntry("from-a", "AES", new byte[16], new SoftwareKeyStore.Meta()));
        sb.put(sb.newSecretEntry("from-b2", "AES", new byte[16], new SoftwareKeyStore.Meta()));
        check(sa.get("from-a") != null && sa.get("from-b2") != null && sb.get("from-a") != null, "two processes: interleaved writes both kept");
        // memory-only store (no data dir): works, nothing on disk
        SoftwareAndroidKeyStore.install(new SoftwareKeyStore(null, LOG));
        KeyStore km = ks();
        aes("mem", 128, "GCM", "NoPadding");
        check(km.containsAlias("mem") && !km.containsAlias("p-gcm"), "memory-only store: own keys, not another store's");
    }

    // ---- androidx.security MasterKey / Tink AndroidKeystoreKmsClient / EncryptedSharedPreferences flow -----
    static void encryptedPrefsFlow() throws Exception {
        File base = fresh("esp");
        File dir = ksDir(base);
        process(dir, new HostOps());
        String MASTER = "_androidx_security_master_key_";
        // MasterKey.Builder(context).setKeyScheme(AES256_GCM).build() -> MasterKeys.getOrCreate
        KeyStore k = ks();
        check(!k.containsAlias(MASTER), "MasterKey: not there on first run");
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(MASTER, ED).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build());
        g.generateKey();
        // Tink AndroidKeystoreKmsClient.getAead("android-keystore://" + MASTER) -> AndroidKeystoreAesGcm
        KeyStore t = KeyStore.getInstance("AndroidKeyStore"); t.load(null);
        check(t.containsAlias(MASTER), "Tink: keyStore.containsAlias(master)");
        SecretKey master = (SecretKey) t.getKey(MASTER, null);
        // AndroidKeystoreAesGcm.encrypt: Cipher.init(ENCRYPT, key) with no IV -> provider IV; output iv || ct
        byte[] keyset = new byte[32]; new SecureRandom().nextBytes(keyset);
        byte[] aad = "keyset".getBytes("UTF-8");
        Cipher e = Cipher.getInstance("AES/GCM/NoPadding"); e.init(Cipher.ENCRYPT_MODE, master); e.updateAAD(aad);
        byte[] iv = e.getIV(); byte[] wrapped = e.doFinal(keyset);
        eq(iv.length, 12, "Tink: provider-chosen 12-byte GCM IV");
        File prefs = new File(base, "shared_prefs.bin");
        try (DataOutputStream o = new DataOutputStream(new FileOutputStream(prefs))) { o.writeInt(iv.length); o.write(iv); o.writeInt(wrapped.length); o.write(wrapped); }
        // MasterKey.isKeyStoreBacked / isStrongBoxBacked (KeyInfo via SecretKeyFactory)
        KeyInfo info = (KeyInfo) SecretKeyFactory.getInstance(master.getAlgorithm(), "AndroidKeyStore").getKeySpec(master, KeyInfo.class);
        check(!info.isInsideSecureHardware() && info.getSecurityLevel() == KeyProperties.SECURITY_LEVEL_SOFTWARE, "MasterKey: KeyInfo says software, not StrongBox");
        // the app restarts: the prefs file is unwrapped with the stored master key
        process(dir, new HostOps());
        KeyStore k2 = ks();
        SecretKey master2 = (SecretKey) k2.getKey(MASTER, null);
        byte[] iv2, wrapped2;
        try (DataInputStream in = new DataInputStream(new FileInputStream(prefs))) { iv2 = new byte[in.readInt()]; in.readFully(iv2); wrapped2 = new byte[in.readInt()]; in.readFully(wrapped2); }
        Cipher dd = Cipher.getInstance("AES/GCM/NoPadding"); dd.init(Cipher.DECRYPT_MODE, master2, new GCMParameterSpec(128, iv2)); dd.updateAAD(aad);
        check(Arrays.equals(dd.doFinal(wrapped2), keyset), "EncryptedSharedPreferences-style: keyset unwrapped after a restart");
        // flutter_secure_storage names the workaround provider
        Cipher w = Cipher.getInstance("AES/GCM/NoPadding", "AndroidKeyStoreBCWorkaround");
        w.init(Cipher.ENCRYPT_MODE, master2);
        check(w.doFinal(new byte[] {1}).length == 17 && w.getProvider().getName().equals("AndroidKeyStoreBCWorkaround"), "Cipher from AndroidKeyStoreBCWorkaround on a stored key");
        Mac wm = Mac.getInstance("HmacSHA256", "AndroidKeyStoreBCWorkaround"); wm.init(new SecretKeySpec(new byte[32], "HmacSHA256"));
        eq(wm.doFinal().length, 32, "Mac from AndroidKeyStoreBCWorkaround");
        // tampered ciphertext still fails (no fake success)
        wrapped2[0] ^= 1;
        Cipher bad = Cipher.getInstance("AES/GCM/NoPadding"); bad.init(Cipher.DECRYPT_MODE, master2, new GCMParameterSpec(128, iv2)); bad.updateAAD(aad);
        check(thrown(() -> bad.doFinal(wrapped2)).startsWith("AEADBadTagException"), "tampered ciphertext: AEADBadTagException");
    }

    // ---- KeyInfo reports software ---------------------------------------------------------------------------
    static void keyInfo() throws Exception {
        File base = fresh("info");
        process(ksDir(base), new HostOps());
        KeyStore k = ks();
        int before = AdapterLog.count("[PARTIAL]");
        KeyGenerator g = KeyGenerator.getInstance("AES", "AndroidKeyStore");
        g.init(spec("auth", ED).setBlockModes("GCM").setEncryptionPaddings("NoPadding").setUserAuthenticationRequired(true)
                .setUserAuthenticationParameters(30, KeyProperties.AUTH_DEVICE_CREDENTIAL).setKeyValidityEnd(new Date(4000000000000L)).setMaxUsageCount(5).build());
        SecretKey ak = g.generateKey();
        KeyInfo i = (KeyInfo) SecretKeyFactory.getInstance("AES", "AndroidKeyStore").getKeySpec(ak, KeyInfo.class);
        check(!i.isInsideSecureHardware(), "KeyInfo: isInsideSecureHardware false");
        eq(i.getSecurityLevel(), KeyProperties.SECURITY_LEVEL_SOFTWARE, "KeyInfo: SECURITY_LEVEL_SOFTWARE");
        check(!i.isUserAuthenticationRequirementEnforcedBySecureHardware(), "KeyInfo: user auth not enforced by secure hardware");
        eq(i.getKeystoreAlias(), "auth", "KeyInfo: alias");
        eq(i.getOrigin(), KeyProperties.ORIGIN_GENERATED, "KeyInfo: origin GENERATED");
        eq(i.getKeySize(), 128, "KeyInfo: key size (AES default 128: the spec set none)");
        eq(i.getPurposes(), ED, "KeyInfo: purposes");
        eq(Arrays.asList(i.getEncryptionPaddings()), Arrays.asList("NoPadding"), "KeyInfo: paddings");
        check(i.isUserAuthenticationRequired(), "KeyInfo: user auth required recorded ([PARTIAL]: not enforced)");
        eq(i.getUserAuthenticationValidityDurationSeconds(), 30, "KeyInfo: auth timeout");
        eq(i.getUserAuthenticationType(), KeyProperties.AUTH_DEVICE_CREDENTIAL, "KeyInfo: auth type");
        eq(i.getKeyValidityForConsumptionEnd(), new Date(4000000000000L), "KeyInfo: validity end");
        eq(i.getRemainingUsageCount(), 5, "KeyInfo: usage count as configured");
        check(gcmRoundTrip(ak, k.getKey("auth", null)).length > 0, "user-auth key usable without authentication ([PARTIAL], westlake's choice)");
        check(AdapterLog.count("user authentication / confirmation / presence") == 1, "[PARTIAL] for not-enforced user auth logged once");
        g.init(spec("auth2", ED).setUserAuthenticationRequired(true).build()); g.generateKey();
        check(AdapterLog.count("user authentication / confirmation / presence") == 1, "... and not again for the next such key");
        check(AdapterLog.count("not hardware-backed") == 1, "[PARTIAL] software / not enforced purposes logged once");
        KeyGenerator h = KeyGenerator.getInstance("HmacSHA384", "AndroidKeyStore"); h.init(spec("h384", SV).build());
        KeyInfo hi = (KeyInfo) SecretKeyFactory.getInstance("HmacSHA384", "AndroidKeyStore").getKeySpec(h.generateKey(), KeyInfo.class);
        eq(Arrays.asList(hi.getDigests()), Arrays.asList("SHA-384"), "KeyInfo HMAC: the implied digest");
        eq(hi.getKeySize(), 384, "KeyInfo HMAC: size");
        eq(hi.getRemainingUsageCount(), -1, "KeyInfo: unrestricted usage");
        // private keys: KeyFactory
        KeyPair ec = pair("EC", spec("info-ec", SV).setDigests("SHA-256", "SHA-512").build());
        KeyInfo ei = KeyFactory.getInstance("EC", "AndroidKeyStore").getKeySpec(k.getKey("info-ec", null), KeyInfo.class);
        check(!ei.isInsideSecureHardware() && ei.getSecurityLevel() == KeyProperties.SECURITY_LEVEL_SOFTWARE, "KeyInfo EC: software");
        eq(ei.getKeySize(), 256, "KeyInfo EC: 256");
        eq(Arrays.asList(ei.getDigests()), Arrays.asList("SHA-256", "SHA-512"), "KeyInfo EC: digests");
        KeyInfo ri = KeyFactory.getInstance("RSA", "AndroidKeyStore").getKeySpec(pair("RSA", spec("info-rsa", SV).setKeySize(1024).build()).getPrivate(), KeyInfo.class);
        eq(ri.getKeySize(), 1024, "KeyInfo RSA: 1024");
        eq(thrown(() -> KeyFactory.getInstance("EC", "AndroidKeyStore").getKeySpec(ec.getPublic(), KeyInfo.class)).startsWith("InvalidKeySpecException: Unsupported key type"), true, "KeyInfo of a public key: refused (AOSP)");
        X509EncodedKeySpec x = KeyFactory.getInstance("EC", "AndroidKeyStore").getKeySpec(ec.getPublic(), X509EncodedKeySpec.class);
        check(Arrays.equals(x.getEncoded(), ec.getPublic().getEncoded()), "KeyFactory: X509EncodedKeySpec of the public key");
        eq(thrown(() -> KeyFactory.getInstance("EC", "AndroidKeyStore").getKeySpec(ec.getPrivate(), PKCS8EncodedKeySpec.class)), "InvalidKeySpecException: Key material export of Android Keystore private keys is not supported", "KeyFactory: no PKCS#8 export (AOSP)");
        KeyPairGenerator pg = KeyPairGenerator.getInstance("EC"); pg.initialize(256);
        PrivateKey foreign = pg.generateKeyPair().getPrivate();
        eq(thrown(() -> KeyFactory.getInstance("EC", "AndroidKeyStore").getKeySpec(foreign, KeyInfo.class)).startsWith("InvalidKeySpecException: Unsupported key type"), true, "KeyInfo of a key not from the store: refused");
        eq(thrown(() -> KeyFactory.getInstance("RSA", "AndroidKeyStore").getKeySpec(ec.getPrivate(), KeyInfo.class)).startsWith("InvalidKeySpecException: Unsupported key algorithm: EC"), true, "KeyFactory RSA on an EC key: refused");
        eq(thrown(() -> SecretKeyFactory.getInstance("AES", "AndroidKeyStore").getKeySpec(new SecretKeySpec(new byte[16], "AES"), KeyInfo.class)), "InvalidKeySpecException: Only Android KeyStore secret keys supported: javax.crypto.spec.SecretKeySpec", "SecretKeyFactory: foreign key refused (AOSP)");
        eq(thrown(() -> SecretKeyFactory.getInstance("AES", "AndroidKeyStore").getKeySpec(ak, SecretKeySpec.class)), "InvalidKeySpecException: Key material export of Android KeyStore keys is not supported", "SecretKeyFactory: no material export (AOSP)");
        eq(thrown(() -> SecretKeyFactory.getInstance("AES", "AndroidKeyStore").generateSecret(new SecretKeySpec(new byte[16], "AES"))), "InvalidKeySpecException: To generate secret key in Android Keystore, use KeyGenerator initialized with android.security.keystore.KeyGenParameterSpec", "SecretKeyFactory.generateSecret refused (AOSP)");
        eq(thrown(() -> KeyFactory.getInstance("EC", "AndroidKeyStore").generatePublic(x)), "InvalidKeySpecException: To generate a key pair in Android Keystore, use KeyPairGenerator initialized with android.security.keystore.KeyGenParameterSpec", "KeyFactory.generatePublic refused (AOSP)");
        // KeyInfo never claims hardware for any key in the store
        for (String alias : Collections.list(k.aliases())) {
            Key key = k.getKey(alias, null);
            if (key == null) continue;
            KeyInfo ki = key instanceof SecretKey
                    ? (KeyInfo) SecretKeyFactory.getInstance(key.getAlgorithm(), "AndroidKeyStore").getKeySpec((SecretKey) key, KeyInfo.class)
                    : KeyFactory.getInstance(key.getAlgorithm(), "AndroidKeyStore").getKeySpec(key, KeyInfo.class);
            check(!ki.isInsideSecureHardware() && ki.getSecurityLevel() == 0 && !ki.isUserAuthenticationRequirementEnforcedBySecureHardware(), "KeyInfo of " + alias + ": software");
        }
    }

    // ---- attestation and StrongBox: refused as AOSP refuses on a device without them ------------------------
    static void attestationAndStrongBox() throws Exception {
        File base = fresh("att");
        process(ksDir(base), new HostOps());
        KeyStore k = ks();
        Throwable t = thrownT(() -> pair("EC", spec("attested", SV).setAttestationChallenge(new byte[] {1, 2, 3}).build()));
        check(t instanceof ProviderException && "Failed to generate key pair.".equals(t.getMessage()), "attestation challenge: ProviderException (AOSP generateKeyPair) " + t);
        check(t != null && t.getCause() instanceof android.security.KeyStoreException
                && ((android.security.KeyStoreException) t.getCause()).getErrorCode() == -74, "... caused by KeyStoreException KM_ERROR_ATTESTATION_KEYS_NOT_PROVISIONED (-74)");
        check(!k.containsAlias("attested"), "attestation refused: nothing stored, no chain made up");
        check(AdapterLog.count("key attestation requested for attested") == 1, "attestation refusal logged");
        eq(thrown(() -> pair("EC", spec("ak", SV).setAttestKeyAlias("other").build())), "InvalidAlgorithmParameterException: AttestKey specified but no attestation challenge provided", "attest key without challenge (AOSP)");
        Throwable sb = thrownT(() -> pair("EC", spec("sb", SV).setIsStrongBoxBacked(true).build()));
        check(sb instanceof StrongBoxUnavailableException, "StrongBox pair: StrongBoxUnavailableException " + sb);
        check(sb != null && sb.getCause() instanceof android.security.KeyStoreException && ((android.security.KeyStoreException) sb.getCause()).getErrorCode() == -68, "... cause KM_ERROR_HARDWARE_TYPE_UNAVAILABLE");
        Throwable sk = thrownT(() -> { KeyGenerator g = KeyGenerator.getInstance("AES", "AndroidKeyStore"); g.init(spec("sbk", ED).setIsStrongBoxBacked(true).build()); return g.generateKey(); });
        check(sk instanceof StrongBoxUnavailableException && "Failed to generate key".equals(sk.getMessage()), "StrongBox secret key: StrongBoxUnavailableException (AOSP)");
        check(!k.containsAlias("sb") && !k.containsAlias("sbk"), "StrongBox refused: nothing stored");
        eq(thrown(() -> { k.setEntry("sbi", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "AES")), new KeyProtection.Builder(ED).setIsStrongBoxBacked(true).build()); return null; }), "KeyStoreException: Failed to import secret key.", "StrongBox import refused");
    }

    // ---- KeyStore API semantics -----------------------------------------------------------------------------
    static void keyStoreApi() throws Exception {
        File base = fresh("api");
        process(ksDir(base), new HostOps());
        KeyStore k = ks();
        // import a secret key with KeyProtection
        k.setEntry("imp", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[] {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16}, "AES")),
                new KeyProtection.Builder(ED).setBlockModes("GCM").setEncryptionPaddings("NoPadding").build());
        Key imp = k.getKey("imp", null);
        check(imp instanceof SoftwareKeyStore.KsSecretKey && imp.getEncoded()[15] == 16, "import AES with KeyProtection: stored");
        KeyInfo ii = (KeyInfo) SecretKeyFactory.getInstance("AES", "AndroidKeyStore").getKeySpec((SecretKey) imp, KeyInfo.class);
        eq(ii.getOrigin(), KeyProperties.ORIGIN_IMPORTED, "imported key: origin IMPORTED");
        eq(ii.getKeySize(), 128, "imported key: size");
        eq(thrown(() -> { k.setEntry("x", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "AES")), null); return null; }), "KeyStoreException: Protection parameters must be specified when importing a symmetric key", "import AES without KeyProtection (AOSP)");
        eq(thrown(() -> { k.setEntry("x", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "AES")), new KeyStore.PasswordProtection(null)); return null; }), "KeyStoreException: Unsupported protection parameter class: java.security.KeyStore$PasswordProtection. Supported: android.security.keystore.KeyProtection", "import with PasswordProtection (AOSP)");
        eq(thrown(() -> { k.setEntry("x", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "DES")), new KeyProtection.Builder(ED).build()); return null; }), "KeyStoreException: Unsupported secret key algorithm: DES", "import DES refused");
        eq(thrown(() -> { k.setEntry("x", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "AES")), new KeyProtection.Builder(ED).setBlockModes("ECB").build()); return null; }), "KeyStoreException: Randomized encryption (IND-CPA) required but may be violated by block mode: ECB. See KeyProtection documentation.", "import ECB with randomized: refused");
        eq(thrown(() -> { k.setEntry("x", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "HmacSHA256")), new KeyProtection.Builder(SV).setDigests("SHA-1").build()); return null; }).startsWith("KeyStoreException: Unsupported digests specification"), true, "import HMAC with the wrong digest: refused");
        k.setEntry("ih", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[20], "HmacSHA1")), new KeyProtection.Builder(SV).build());
        eq(Arrays.asList(((KeyInfo) SecretKeyFactory.getInstance("HmacSHA1", "AndroidKeyStore").getKeySpec((SecretKey) k.getKey("ih", null), KeyInfo.class)).getDigests()), Arrays.asList("SHA-1"), "import HMAC: implied digest");
        check(!k.containsAlias("x"), "refused imports: nothing stored");
        // a stored key set again under its own alias: no-op; under another alias: refused
        k.setKeyEntry("imp", imp, null, null);
        eq(thrown(() -> { k.setKeyEntry("other", imp, null, null); return null; }), "KeyStoreException: Can only replace keys with same alias: other != imp", "a store key under another alias: refused (AOSP)");
        eq(thrown(() -> { k.setEntry("imp", new KeyStore.SecretKeyEntry((SecretKey) imp), new KeyProtection.Builder(ED).build()); return null; }), "KeyStoreException: Modifying KeyStore-backed key using protection parameters not supported", "re-protecting a store key: refused (AOSP)");
        eq(thrown(() -> { k.setKeyEntry("pw", new SecretKeySpec(new byte[16], "AES"), "pw".toCharArray(), null); return null; }), "KeyStoreException: entries cannot be protected with passwords", "password: refused (AOSP)");
        eq(thrown(() -> { k.setKeyEntry("raw", new byte[16], null); return null; }), "KeyStoreException: Operation not supported because key encoding is unknown", "setKeyEntry(byte[]) (AOSP)");
        // import a private key (legacy params when none given)
        KeyPairGenerator pg = KeyPairGenerator.getInstance("RSA"); pg.initialize(1024);
        KeyPair kp = pg.generateKeyPair();
        X509Certificate selfCert = SelfSignedCertificate.create(kp.getPublic(), kp.getPrivate(), new X500Principal("CN=imported"), BigInteger.TEN, new Date(0), new Date(1000000000000L));
        k.setKeyEntry("ipriv", kp.getPrivate(), null, new Certificate[] {selfCert});
        check(k.isKeyEntry("ipriv") && k.getCertificate("ipriv").equals(selfCert), "import private key with its chain");
        KeyInfo pi = KeyFactory.getInstance("RSA", "AndroidKeyStore").getKeySpec(k.getKey("ipriv", null), KeyInfo.class);
        eq(pi.getOrigin(), KeyProperties.ORIGIN_IMPORTED, "imported private key: origin IMPORTED");
        eq(pi.getPurposes(), ED | SV, "imported without KeyProtection: AOSP legacy purposes");
        eq(pi.getKeySize(), 1024, "imported private key: size");
        check(signVerify("SHA256withRSA", (PrivateKey) k.getKey("ipriv", null), kp.getPublic()), "imported private key works");
        eq(thrown(() -> { new SoftwareAndroidKeyStore.Store().engineSetKeyEntry("np", kp.getPrivate(), null, new Certificate[0]); return null; }), "KeyStoreException: Must supply at least one Certificate with PrivateKey", "private key without chain (AOSP)");
        // replace the chain of a stored key
        PrivateKey stored = (PrivateKey) k.getKey("ipriv", null);
        X509Certificate cert2 = SelfSignedCertificate.create(kp.getPublic(), kp.getPrivate(), new X500Principal("CN=renewed"), BigInteger.TWO, new Date(0), new Date(1000000000000L));
        k.setKeyEntry("ipriv", stored, null, new Certificate[] {cert2, selfCert});
        eq(k.getCertificateChain("ipriv").length, 2, "updating a stored key's chain");
        eq(pi.getPurposes(), ((KeyInfo) KeyFactory.getInstance("RSA", "AndroidKeyStore").getKeySpec(k.getKey("ipriv", null), KeyInfo.class)).getPurposes(), "... authorizations unchanged");
        // trusted certificates
        k.setCertificateEntry("ca", selfCert);
        check(k.isCertificateEntry("ca") && k.getKey("ca", null) == null && k.getCertificateChain("ca") == null, "trusted certificate entry");
        eq(k.getCertificateAlias(selfCert), "ca", "getCertificateAlias: certificate entry when no key entry has it as leaf");
        eq(k.getCertificateAlias(cert2), "ipriv", "getCertificateAlias: the key entry first");
        eq(thrown(() -> { k.setCertificateEntry("ipriv", selfCert); return null; }), "KeyStoreException: Entry exists and is not a trusted certificate", "certificate over a key entry (AOSP)");
        check(k.getEntry("ca", null) instanceof KeyStore.TrustedCertificateEntry, "getEntry: TrustedCertificateEntry");
        k.setEntry("ca", new KeyStore.TrustedCertificateEntry(cert2), null);
        eq(k.getCertificate("ca"), cert2, "setEntry(TrustedCertificateEntry) replaces");
        eq(thrown(() -> { k.setEntry("e", null, null); return null; }).startsWith("NullPointerException") || thrown(() -> { k.setEntry("e", null, null); return null; }).startsWith("KeyStoreException"), true, "setEntry(null) refused");
        // load / store
        eq(thrown(() -> { KeyStore.getInstance("AndroidKeyStore").load(new ByteArrayInputStream(new byte[0]), null); return null; }), "IllegalArgumentException: InputStream not supported", "load(stream) (AOSP)");
        eq(thrown(() -> { KeyStore.getInstance("AndroidKeyStore").load(null, "x".toCharArray()); return null; }), "IllegalArgumentException: password not supported", "load(null, password) (AOSP)");
        eq(thrown(() -> { k.store(new ByteArrayOutputStream(), null); return null; }), "UnsupportedOperationException: Can not serialize AndroidKeyStore to OutputStream", "store (AOSP)");
        KeyStore p = KeyStore.getInstance("AndroidKeyStore");
        p.load(new android.security.keystore2.AndroidKeyStoreLoadStoreParameter(-1));
        check(p.containsAlias("imp"), "load(AndroidKeyStoreLoadStoreParameter(app namespace))");
        eq(thrown(() -> { KeyStore.getInstance("AndroidKeyStore").load(new android.security.keystore2.AndroidKeyStoreLoadStoreParameter(102)); return null; }), "IllegalArgumentException: Keystore namespace 102 not available: the software keystore holds the app's own keys only", "load(Wi-Fi namespace): refused");
        eq(thrown(() -> { KeyStore.getInstance("AndroidKeyStore").load(() -> null); return null; }).startsWith("IllegalArgumentException: Unsupported param type"), true, "load(other LoadStoreParameter) (AOSP)");
    }

    // ---- review F1 (#100): never write what the reader rejects ---------------------------------------------
    static void aliasesAndReadBack() throws Exception {
        File dir = ksDir(fresh("alias"));
        process(dir, new HostOps());
        KeyStore k = ks();
        aes("victim", 128, "GCM", "NoPadding");
        // P2: an alias over 1 MiB
        char[] big = new char[(1 << 20) + 10]; Arrays.fill(big, 'A');
        Throwable t = thrownT(() -> aes(new String(big), 128, "GCM", "NoPadding"));
        check(t instanceof ProviderException && t.getCause() instanceof KeyStoreException && t.getCause().getMessage().startsWith("Invalid alias: 1048586 bytes"), "P2 1 MiB+ alias: refused at generate (" + t + ")");
        char[] edge = new char[SoftwareKeyStore.MAX_ALIAS_BYTES]; Arrays.fill(edge, 'b');
        aes(new String(edge), 128, "GCM", "NoPadding");
        check(k.containsAlias(new String(edge)), "alias of MAX_ALIAS_BYTES: accepted");
        char[] over = new char[SoftwareKeyStore.MAX_ALIAS_BYTES + 1]; Arrays.fill(over, 'b');
        check(thrownT(() -> aes(new String(over), 128, "GCM", "NoPadding")) instanceof ProviderException, "alias of MAX_ALIAS_BYTES + 1: refused");
        // P3: lone surrogates (both encode to '?')
        for (String lone : new String[] {"\uD800", "\uDC00", "x\uDBFF"}) {
            Throwable tl = thrownT(() -> aes(lone, 128, "GCM", "NoPadding"));
            check(tl instanceof ProviderException && tl.getCause().getMessage().startsWith("Invalid alias: not well-formed UTF-16"), "P3 lone-surrogate alias refused (" + tl + ")");
        }
        eq(thrown(() -> { k.setEntry("\uD800", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "AES")), new KeyProtection.Builder(ED).build()); return null; }),
                "KeyStoreException: Failed to import secret key.", "lone-surrogate alias: import refused");
        KeyPair ckp = pairJdk();
        X509Certificate cc = SelfSignedCertificate.create(ckp.getPublic(), ckp.getPrivate(), new X500Principal("CN=c"), BigInteger.ONE, new Date(0), new Date(1000));
        eq(thrown(() -> { k.setCertificateEntry("\uDC00", cc); return null; }), "KeyStoreException: Couldn't insert certificate.", "lone-surrogate alias: certificate refused");
        aes("emoji-\uD83D\uDE00", 128, "GCM", "NoPadding");
        // a chain longer than the reader takes: refused by the write-path read-back, not committed
        KeyPair kp = pairJdk();
        X509Certificate c = SelfSignedCertificate.create(kp.getPublic(), kp.getPrivate(), new X500Principal("CN=long"), BigInteger.ONE, new Date(0), new Date(1000000000000L));
        Certificate[] chain = new Certificate[65]; Arrays.fill(chain, c);
        Throwable tc = thrownT(() -> { k.setKeyEntry("longchain", kp.getPrivate(), null, chain); return null; });
        check(tc instanceof KeyStoreException && tc.getCause() instanceof SoftwareKeyStore.StoreUnavailableException
                && tc.getCause().getMessage().startsWith("keystore file would not read back"), "65-certificate chain: the write that would not read back is refused (" + tc + ")");
        // the next process: every earlier key is there, nothing was quarantined
        process(dir, new HostOps());
        KeyStore k2 = ks();
        check(k2.containsAlias("victim") && k2.containsAlias("emoji-\uD83D\uDE00") && k2.containsAlias(new String(edge)), "after the refusals a reload keeps every key (victim, emoji, 4 KiB alias)");
        eq(k2.size(), 3, "... and nothing else");
        eq(dir.listFiles((d, name) -> name.contains(".corrupt-")).length, 0, "... and nothing was quarantined");
        eq(thrown(() -> { SoftwareKeyStore.checkAlias("ok"); return null; }), "none", "checkAlias: a plain alias");
    }

    static KeyPair pairJdk() throws Exception { KeyPairGenerator g = KeyPairGenerator.getInstance("RSA"); g.initialize(1024); return g.generateKeyPair(); }

    // ---- review M14: generated material is random -------------------------------------------------------------
    static void keyMaterial() throws Exception {
        File dir = ksDir(fresh("material"));
        process(dir, new HostOps());
        Set<String> seen = new HashSet<>();
        byte[] iv = new byte[12];
        Set<String> cts = new HashSet<>();
        for (int i = 0; i < 4; i++) {
            SecretKey key = aes("m" + i, 256, "GCM", "NoPadding");
            byte[] m = key.getEncoded();
            int zeros = 0; for (byte b : m) if (b == 0) zeros++;
            check(zeros < m.length / 2, "AES key " + i + ": not (mostly) zero bytes");
            check(seen.add(Base64.getEncoder().encodeToString(m)), "AES key " + i + ": differs from every earlier key");
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(128, iv));
            cts.add(Base64.getEncoder().encodeToString(c.doFinal(new byte[16])));
        }
        eq(cts.size(), 4, "same plaintext and IV under the four keys: four different ciphertexts");
        for (String alg : new String[] {"HmacSHA1", "HmacSHA256", "HmacSHA512"}) {
            KeyGenerator g = KeyGenerator.getInstance(alg, "AndroidKeyStore");
            g.init(spec(alg + "-a", SV).build()); byte[] a = g.generateKey().getEncoded();
            g.init(spec(alg + "-b", SV).build()); byte[] b = g.generateKey().getEncoded();
            check(!Arrays.equals(a, b) && !Arrays.equals(a, new byte[a.length]), alg + ": two generated keys differ, neither all zero");
        }
        SoftwareAndroidKeyStore.install(new SoftwareKeyStore(null, LOG));
        check(!Arrays.equals(aes("mem1", 128, "GCM", "NoPadding").getEncoded(), aes("mem2", 128, "GCM", "NoPadding").getEncoded()), "memory-only store: keys differ too");
    }

    // ---- review nits F2 / F3 / F5 -----------------------------------------------------------------------------
    static void reviewNits() throws Exception {
        File dir = ksDir(fresh("nits"));
        process(dir, new HostOps());
        KeyStore k = ks();
        // F3: RSA ENCRYPT + NoPadding with randomized encryption required (AOSP IND-CPA rule)
        eq(thrown(() -> pair("RSA", spec("rsa-none", ED).setKeySize(1024).setEncryptionPaddings("NoPadding").build())),
                "InvalidAlgorithmParameterException: Randomized encryption (IND-CPA) required but may be violated by padding scheme: NoPadding. See android.security.keystore.KeyGenParameterSpec documentation.",
                "F3 RSA ENCRYPT + NoPadding, randomized: refused (AOSP)");
        pair("RSA", spec("rsa-none-ok", ED).setKeySize(1024).setEncryptionPaddings("NoPadding").setRandomizedEncryptionRequired(false).build());
        check(k.containsAlias("rsa-none-ok") && !k.containsAlias("rsa-none"), "F3 ... allowed without the randomized requirement");
        pair("RSA", spec("rsa-sign-none", SV).setKeySize(1024).setEncryptionPaddings("NoPadding").build());
        check(k.containsAlias("rsa-sign-none"), "F3 ... the rule needs PURPOSE_ENCRYPT");
        KeyPair kp = pairJdk();
        X509Certificate c = SelfSignedCertificate.create(kp.getPublic(), kp.getPrivate(), new X500Principal("CN=n"), BigInteger.ONE, new Date(0), new Date(1000000000000L));
        eq(thrown(() -> { k.setEntry("imp-none", new KeyStore.PrivateKeyEntry(kp.getPrivate(), new Certificate[] {c}), new KeyProtection.Builder(ED).setEncryptionPaddings("NoPadding").build()); return null; }),
                "KeyStoreException: Randomized encryption (IND-CPA) required but is violated by encryption padding mode: NoPadding. See KeyProtection documentation.", "F3 import RSA ENCRYPT + NoPadding: refused (AOSP)");
        k.setEntry("imp-oaep", new KeyStore.PrivateKeyEntry(kp.getPrivate(), new Certificate[] {c}), new KeyProtection.Builder(ED).setEncryptionPaddings("OAEPPadding").build());
        check(k.containsAlias("imp-oaep"), "F3 import with OAEP: stored");
        // F2: the runtime line names caller IVs and block modes
        check(AdapterLog.count("accepts caller-provided IVs") == 1 && AdapterLog.count("works in any block mode") == 1, "F2 [PARTIAL] names caller-provided IVs and block-mode non-enforcement");
        // F5: a later process that only uses a stored auth-required key logs the auth [PARTIAL] too
        KeyGenerator g = KeyGenerator.getInstance("AES", "AndroidKeyStore");
        g.init(spec("needs-auth", ED).setUserAuthenticationRequired(true).build());
        g.generateKey();
        k.setEntry("plain", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "AES")), new KeyProtection.Builder(ED).build());
        SoftwareAndroidKeyStore.resetPartialLogForTest();   // a new process
        process(dir, new HostOps());
        KeyStore k2 = ks();
        int before = AdapterLog.count("user authentication / confirmation / presence");
        k2.getKey("plain", null);
        eq(AdapterLog.count("user authentication / confirmation / presence"), before, "F5 a key without auth requirements: no auth [PARTIAL]");
        k2.getKey("needs-auth", null);
        eq(AdapterLog.count("user authentication / confirmation / presence"), before + 1, "F5 first use of a stored auth-required key in a new process: auth [PARTIAL]");
        k2.getEntry("needs-auth", null);
        eq(AdapterLog.count("user authentication / confirmation / presence"), before + 1, "F5 ... once per process");
    }

    // ---- a store that fails its checksum is moved aside, never half-read ------------------------------------
    static void corruptRecovery() throws Exception {
        for (String how : new String[] {"flip", "created", "truncate", "magic", "garbage", "badcount"}) {
            File base = fresh("corrupt-" + how);
            File dir = ksDir(base);
            HostOps ops = new HostOps();
            process(dir, ops);
            aes("victim", 128, "GCM", "NoPadding");
            pair("EC", spec("victim-ec", SV).build());
            File db = new File(dir, "keystore.db");
            byte[] good = Files.readAllBytes(db.toPath());
            byte[] bad;
            switch (how) {
                case "flip": bad = good.clone(); bad[good.length / 2] ^= 0x40; break;
                case "created": bad = good.clone(); bad[SoftwareKeyStore.HEADER_LEN + 4 + 4 + "victim".length() + 1 + 5] ^= 0x01; break;
                case "truncate": bad = Arrays.copyOf(good, good.length - 9); break;
                case "magic": bad = good.clone(); bad[0] = 'X'; break;
                case "garbage": bad = "not a keystore at all".getBytes("UTF-8"); break;
                default: {   // a well-formed checksum over a bad entry count
                    bad = good.clone(); bad[24] = 0x7f;
                    java.util.zip.CRC32 crc = new java.util.zip.CRC32(); crc.update(bad, 0, bad.length - 4);
                    int v = (int) crc.getValue();
                    bad[bad.length - 4] = (byte) (v >>> 24); bad[bad.length - 3] = (byte) (v >>> 16); bad[bad.length - 2] = (byte) (v >>> 8); bad[bad.length - 1] = (byte) v;
                }
            }
            Files.write(db.toPath(), bad);
            process(dir, ops);   // the next process
            KeyStore k = ks();
            check(!k.containsAlias("victim") && k.size() == 0, how + ": a corrupt store reads as empty, not half-read");
            File[] aside = dir.listFiles((d, name) -> name.startsWith("keystore.db.corrupt-"));
            check(aside != null && aside.length == 1 && Arrays.equals(Files.readAllBytes(aside[0].toPath()), bad), how + ": moved aside with its bytes kept (never deleted)");
            check(!db.exists(), how + ": no store until the next write");
            eq(ops.count("failed its checksum; moved aside"), 1, how + ": the move is logged as an error, once");
            SecretKey fresh = aes("victim", 128, "GCM", "NoPadding");
            check(k.containsAlias("victim") && gcmRoundTrip(fresh, k.getKey("victim", null)).length > 0, how + ": the app starts over and its new key works");
            eq(dir.listFiles((d, name) -> name.startsWith("keystore.db.corrupt-")).length, 1, how + ": the aside copy is still there");
        }
        // a corrupt store found by a writer (mutate) is moved aside too, and the write goes through
        File base = fresh("corrupt-write");
        File dir = ksDir(base);
        HostOps ops = new HostOps();
        SoftwareKeyStore s = process(dir, ops);
        aes("a", 128, "GCM", "NoPadding");
        File db = new File(dir, "keystore.db");
        Files.write(db.toPath(), new byte[] {1, 2, 3});
        aes("b", 128, "GCM", "NoPadding");   // without a read first
        eq(s.aliases(), Arrays.asList("b"), "corrupt store met by a write: moved aside, the write stands alone");
        eq(dir.listFiles((d, name) -> name.startsWith("keystore.db.corrupt-")).length, 1, "... the corrupt bytes kept aside");
        // a corrupt store that cannot be moved aside is never overwritten: the write is refused (review M10)
        File dir10 = ksDir(fresh("corrupt-nomove"));
        HostOps ops10 = new HostOps();
        process(dir10, ops10);
        aes("x", 128, "GCM", "NoPadding");
        File db10 = new File(dir10, "keystore.db");
        byte[] junk = "corrupt and stuck".getBytes("UTF-8");
        Files.write(db10.toPath(), junk);
        ops10.failRenameTo = ".corrupt-";
        Throwable t10 = thrownT(() -> aes("y", 128, "GCM", "NoPadding"));
        check(t10 instanceof ProviderException && t10.getCause() instanceof SoftwareKeyStore.StoreUnavailableException
                && t10.getCause().getMessage().startsWith("corrupt keystore file not moved aside"), "corrupt store not movable: generateKey refused (" + t10 + ")");
        check(Arrays.equals(Files.readAllBytes(db10.toPath()), junk), "... the corrupt bytes are not overwritten");
        ops10.failRenameTo = null;
        aes("y", 128, "GCM", "NoPadding");
        check(ks().containsAlias("y") && dir10.listFiles((d, name) -> name.startsWith("keystore.db.corrupt-")).length == 1, "... once the move works: moved aside, then written");
        // quarantine only touches the bytes it saw
        KeyStoreFile f = new KeyStoreFile(dir, ops);
        Object tok = f.lock();
        check(!f.quarantine(new byte[] {9}, 1L), "quarantine: a store that changed since it was read is not moved");
        check(db.exists(), "... and stays in place");
        f.unlock(tok);
    }

    // ---- file modes, the write sequence, failed writes ------------------------------------------------------
    static void fileModesAndWrites() throws Exception {
        File base = fresh("modes");
        File dir = ksDir(base);
        HostOps ops = new HostOps();
        process(dir, ops);
        aes("m", 128, "GCM", "NoPadding");
        eq(Files.getPosixFilePermissions(dir.toPath()), DIR_MODE, "store dir 0700");
        eq(Files.getPosixFilePermissions(new File(dir, "keystore.db").toPath()), FILE_MODE, "keystore.db 0600");
        eq(Files.getPosixFilePermissions(new File(dir, "keystore.lock").toPath()), FILE_MODE, "keystore.lock 0600");
        String pid = String.valueOf(ProcessHandle.current().pid());
        List<String> seq = new ArrayList<>(ops.seq);
        int cr = seq.indexOf("create keystore.db.new-" + pid), rn = seq.indexOf("rename keystore.db.new-" + pid + " -> keystore.db"), fs = seq.lastIndexOf("fsync oh_keystore");
        check(cr >= 0 && rn > cr && fs > rn, "write: per-process temp created owner-only, renamed over the store, dir fsynced " + seq);
        check(seq.contains("chmod keystore.lock"), "lock file chmod 0600 when created");
        eq(new TreeSet<>(Arrays.asList(dir.list())), new TreeSet<>(Arrays.asList("keystore.db", "keystore.lock")), "no temp file left");
        // a dead writer's temp is swept by the next writer (under the lock), never the store or the lock file
        Files.write(new File(dir, "keystore.db.new-99999").toPath(), new byte[] {1});
        Files.write(new File(dir, "keystore.db.bak").toPath(), new byte[] {2});
        aes("m2", 128, "GCM", "NoPadding");
        eq(new TreeSet<>(Arrays.asList(dir.list())), new TreeSet<>(Arrays.asList("keystore.db", "keystore.lock", "keystore.db.bak")), "stale temp swept; other names kept");
        KeyStore k = ks();
        // rename fails: nothing changes, the caller gets an error
        byte[] before = Files.readAllBytes(new File(dir, "keystore.db").toPath());
        ops.renameFails = true;
        Throwable t = thrownT(() -> aes("lost", 128, "GCM", "NoPadding"));
        check(t instanceof ProviderException && "Keystore key generation failed".equals(t.getMessage()) && t.getCause() instanceof SoftwareKeyStore.StoreUnavailableException, "rename fails: generateKey -> ProviderException(StoreUnavailable) " + t);
        check(!k.containsAlias("lost"), "rename fails: the key is not there (memory follows the disk)");
        check(Arrays.equals(Files.readAllBytes(new File(dir, "keystore.db").toPath()), before), "rename fails: the store keeps its bytes");
        eq(thrown(() -> { k.deleteEntry("m"); return null; }).startsWith("KeyStoreException: Failed to delete entry: m"), true, "rename fails: deleteEntry -> KeyStoreException");
        check(k.containsAlias("m"), "... and the entry stays");
        eq(thrown(() -> { k.setEntry("ie", new KeyStore.SecretKeyEntry(new SecretKeySpec(new byte[16], "AES")), new KeyProtection.Builder(ED).build()); return null; }), "KeyStoreException: Failed to import secret key.", "rename fails: setEntry -> KeyStoreException");
        ops.renameFails = false;
        eq(new TreeSet<>(Arrays.asList(dir.list())), new TreeSet<>(Arrays.asList("keystore.db", "keystore.lock", "keystore.db.bak")), "failed writes leave no temp file");
        // the write itself fails
        ops.writeFails = true;
        check(thrownT(() -> aes("lost2", 128, "GCM", "NoPadding")) instanceof ProviderException && !k.containsAlias("lost2"), "temp write fails: refused, nothing stored");
        ops.writeFails = false;
        // renamed, but the read-back differs
        ops.afterRename = () -> { try { Files.write(new File(dir, "keystore.db").toPath(), new byte[] {0}, StandardOpenOption.APPEND); } catch (IOException e) { throw new UncheckedIOException(e); } };
        check(thrownT(() -> aes("lost3", 128, "GCM", "NoPadding")) instanceof ProviderException, "read-back differs: refused");
        ops.afterRename = null;
        check(ops.count("store write not verified") == 1, "read-back mismatch logged as an error");
    }

    // ---- lock discipline: in-process mutex first, bounded, refuse rather than write unlocked ----------------
    static void lockDiscipline() throws Exception {
        File base = fresh("lock");
        File dir = ksDir(base);
        HostOps ops = new HostOps();
        KeyStoreFile f = new KeyStoreFile(dir, ops);
        KeyStoreFile f2 = new KeyStoreFile(new File(new File(dir, "sub"), ".."), ops);   // same file, other spelling
        Object t1 = f.lock();
        check(t1 != null, "lock: granted when free");
        new File(dir, "sub").mkdir();
        // same thread again: refused at once (a second descriptor would drop the POSIX lock when closed)
        long w0 = System.nanoTime();
        check(f.lock() == null && f2.lock() == null, "lock: the holding thread is refused a second lock (any spelling of the path)");
        check((System.nanoTime() - w0) / 1_000_000 < 300, "... at once");
        // another thread of this process: waits on the in-process mutex, bounded
        ExecutorService ex = Executors.newCachedThreadPool(r -> { Thread t = new Thread(r); t.setDaemon(true); return t; });
        long w1 = System.nanoTime();
        Future<Object> other = ex.submit(() -> f2.lock());
        Object o = other.get(KeyStoreFile.LOCK_WAIT_MS + 5000, TimeUnit.MILLISECONDS);
        long w1ms = (System.nanoTime() - w1) / 1_000_000;
        check(o == null && w1ms >= KeyStoreFile.LOCK_WAIT_MS - 100 && w1ms < KeyStoreFile.LOCK_WAIT_MS + 1500, "lock: another thread waits the bound, then is refused (" + w1ms + " ms)");
        check(ops.count("held in this process") >= 1, "... logged as held in this process");
        // released within the wait: the other thread gets it
        Future<Object> later = ex.submit(() -> { Object t = f2.lock(); if (t != null) f2.unlock(t); return t; });
        Thread.sleep(300);
        check(!later.isDone(), "lock: the other thread is still waiting while held");
        f.unlock(t1);
        check(later.get(5, TimeUnit.SECONDS) != null, "lock: granted to the waiting thread after release");
        f.unlock(t1);   // twice: nothing
        f.unlock(null);
        Object t2 = f.lock();
        check(t2 != null, "lock: free again after unlock");
        f.unlock(t2);
        // the mutex is keyed by canonical path: two spellings share it
        check(KeyStoreFile.mutexFor(KeyStoreFile.lockKey(new File(dir, "keystore.lock"))) == KeyStoreFile.mutexFor(KeyStoreFile.lockKey(new File(new File(new File(dir, "sub"), ".."), "keystore.lock"))), "in-process mutex keyed by canonical path");
        // a store write while another thread holds the lock: refused after the bound, nothing written
        SoftwareKeyStore s = process(dir, ops);
        Object held = f.lock();
        Future<String> w = ex.submit(() -> thrown(() -> { s.put(s.newSecretEntry("blocked", "AES", new byte[16], new SoftwareKeyStore.Meta())); return null; }));
        String r = w.get(KeyStoreFile.LOCK_WAIT_MS + 5000, TimeUnit.MILLISECONDS);
        eq(r, "StoreUnavailableException: keystore file lock not taken; nothing written", "write while the lock is held: refused (fail closed)");
        check(!new File(dir, "keystore.db").exists() || !s.aliases().contains("blocked"), "... nothing written");
        f.unlock(held);
        ex.shutdownNow();
    }

    /** A LockIo on a virtual monotonic clock: the bound, the retry interval, I/O errors, interrupt. */
    static final class VIo implements KeyStoreFile.LockIo {
        long now = 5_000_000_000L, openCostMs, tryCostMs; boolean openFails, interruptAtSleep;
        int tries, closes, opens; List<Long> sleeps = new ArrayList<>();
        java.util.function.IntFunction<Object> script = x -> Boolean.FALSE;
        public KeyStoreFile.LockHandle open(File f) throws IOException {
            opens++; now += openCostMs * 1_000_000L;
            if (openFails) throw new IOException("open failed: EACCES");
            return new KeyStoreFile.LockHandle() {
                public boolean tryLock() throws IOException { now += tryCostMs * 1_000_000L; Object r = script.apply(tries++); if (r instanceof IOException) throw (IOException) r; return (Boolean) r; }
                public void release() { }
                public void close() { closes++; }
            };
        }
        public long nanoTime() { return now; }
        public void sleep(long ms) throws InterruptedException { sleeps.add(ms); if (interruptAtSleep) throw new InterruptedException(); now += ms * 1_000_000L; }
        long elapsedMs(long from) { return (now - from) / 1_000_000L; }
    }

    static void virtualClock() throws Exception {
        File dir = ksDir(fresh("vclock"));
        long W = KeyStoreFile.LOCK_WAIT_MS, R = KeyStoreFile.LOCK_RETRY_MS;
        check(W >= 1000 && W <= 2000, "lock wait bounded to 1-2 s");
        VIo v = new VIo(); HostOps o = new HostOps(); long t0 = v.now;
        check(new KeyStoreFile(dir, o, v).lock() == null, "held elsewhere throughout: refused");
        check(v.elapsedMs(t0) >= W && v.elapsedMs(t0) < W + R, "... after LOCK_WAIT_MS on the monotonic clock (" + v.elapsedMs(t0) + " ms)");
        check(v.sleeps.stream().allMatch(ms -> ms > 0 && ms <= R) && v.closes == 1, "... retries at most every LOCK_RETRY_MS; handle closed");
        v = new VIo(); v.script = x -> x >= 3;
        KeyStoreFile kf = new KeyStoreFile(dir, o, v);
        Object tok = kf.lock();
        check(tok != null && v.tries == 4 && v.closes == 0, "granted on the 4th try: token, handle kept open");
        kf.unlock(tok);
        check(v.closes == 1, "unlock closes the handle");
        v = new VIo(); v.script = x -> new IOException("ENOLCK");
        check(new KeyStoreFile(dir, o, v).lock() == null && v.tries > 1, "tryLock I/O error throughout: retried, then refused");
        v = new VIo(); v.script = x -> x == 0 ? new IOException("transient") : Boolean.TRUE;
        tok = (kf = new KeyStoreFile(dir, o, v)).lock();
        check(tok != null, "a transient tryLock error, then granted");
        kf.unlock(tok);
        v = new VIo(); v.openCostMs = 1000; v.tryCostMs = 600; t0 = v.now;
        check(new KeyStoreFile(dir, o, v).lock() == null && v.tries == 1 && v.elapsedMs(t0) <= W + 600, "the open and each tryLock count against the bound");
        v = new VIo(); v.openFails = true;
        check(new KeyStoreFile(dir, o, v).lock() == null, "open fails: refused");
        v = new VIo(); v.script = x -> Boolean.TRUE;
        tok = (kf = new KeyStoreFile(dir, o, v)).lock();
        check(tok != null, "after a refusal the in-process mutex is free again");
        kf.unlock(tok);
        v = new VIo(); v.interruptAtSleep = true;
        check(new KeyStoreFile(dir, o, v).lock() == null && Thread.interrupted(), "interrupted while waiting: refused, interrupt status kept");
        v = new VIo(); v.script = x -> Boolean.TRUE;
        tok = (kf = new KeyStoreFile(dir, o, v)).lock();
        check(tok != null, "after an interrupted wait the mutex is free");
        kf.unlock(tok);
    }

    // ---- concurrent writers ---------------------------------------------------------------------------------
    static void inProcessWriters() throws Exception {
        File dir = ksDir(fresh("threads"));
        SoftwareKeyStore s = process(dir, new HostOps());
        ExecutorService ex = Executors.newFixedThreadPool(4);
        List<Future<?>> fs = new ArrayList<>();
        for (int t = 0; t < 4; t++) {
            final int id = t;
            fs.add(ex.submit(() -> { for (int i = 0; i < 8; i++) aes("t" + id + "-" + i, 128, "GCM", "NoPadding"); return null; }));
        }
        for (Future<?> f : fs) f.get(60, TimeUnit.SECONDS);
        ex.shutdown();
        eq(s.size(), 32, "4 threads x 8 keys: all 32 stored, none lost");
        SoftwareKeyStore again = new SoftwareKeyStore(new KeyStoreFile(dir, new HostOps()), LOG);
        eq(again.size(), 32, "... and on disk");
    }

    /** Child JVM: generate {@code n} AES and EC keys named prefix-i in {@code dir}, starting when {@code go} exists. */
    static void writer(File dir, String prefix, int n, File go) throws Exception {
        process(dir, new HostOps());
        System.out.println("READY"); System.out.flush();
        long until = System.currentTimeMillis() + 20000;
        while (!go.exists() && System.currentTimeMillis() < until) Thread.sleep(5);
        for (int i = 0; i < n; i++) {
            aes(prefix + "-aes-" + i, 128, "GCM", "NoPadding");
            if (i % 3 == 0) pair("EC", spec(prefix + "-ec-" + i, SV).build());
        }
        System.out.println("DONE " + KeyStore.getInstance("AndroidKeyStore").getProvider().getName()); System.out.flush();
    }

    static Process child(String... args) throws IOException {
        String java = System.getProperty("java.home") + File.separator + "bin" + File.separator + "java";
        List<String> cmd = new ArrayList<>(Arrays.asList(java, "-cp", System.getProperty("java.class.path"), "adapter.keystore.KeyStoreHostTest"));
        cmd.addAll(Arrays.asList(args));
        return new ProcessBuilder(cmd).redirectErrorStream(true).start();
    }

    static void twoJvmWriters() throws Exception {
        File base = fresh("jvms");
        File dir = ksDir(base);
        File go = new File(base, "go");
        int N = 12;
        Process c1 = child("writer", dir.getPath(), "c1", String.valueOf(N), go.getPath());
        Process c2 = child("writer", dir.getPath(), "c2", String.valueOf(N), go.getPath());
        BufferedReader r1 = new BufferedReader(new InputStreamReader(c1.getInputStream()));
        BufferedReader r2 = new BufferedReader(new InputStreamReader(c2.getInputStream()));
        eq(r1.readLine(), "READY", "JVM 1 ready");
        eq(r2.readLine(), "READY", "JVM 2 ready");
        process(dir, new HostOps());
        Files.write(go.toPath(), new byte[0]);
        for (int i = 0; i < N; i++) aes("p-aes-" + i, 128, "GCM", "NoPadding");   // this JVM writes too
        String d1 = r1.readLine(), d2 = r2.readLine();
        check(c1.waitFor(60, TimeUnit.SECONDS) && c2.waitFor(60, TimeUnit.SECONDS), "both writer JVMs finished");
        check("DONE AndroidKeyStore".equals(d1) && "DONE AndroidKeyStore".equals(d2), "both JVMs wrote through the AndroidKeyStore provider (" + d1 + " / " + d2 + ")");
        eq(c1.exitValue() + c2.exitValue(), 0, "writer JVMs exit 0");
        SoftwareKeyStore check = new SoftwareKeyStore(new KeyStoreFile(dir, new HostOps()), LOG);
        int ecs = 0; for (int i = 0; i < N; i++) if (i % 3 == 0) ecs++;
        eq(check.size(), 3 * N + 2 * ecs, "three JVMs writing at once: every key of every JVM stored (no lost update)");
        process(dir, new HostOps());
        KeyStore k = ks();
        boolean all = true;
        for (String p : new String[] {"c1", "c2"}) for (int i = 0; i < N; i++) all &= k.getKey(p + "-aes-" + i, null) != null;
        check(all, "each JVM's keys readable by the others");
        check(signVerify("SHA256withECDSA", (PrivateKey) k.getKey("c2-ec-0", null), k.getCertificate("c2-ec-0").getPublicKey()), "another JVM's EC key works here");
        eq(dir.listFiles((x, name) -> name.contains(".new-")).length, 0, "no temp file left by any JVM");
    }

    /** Child JVM: hold the store's file lock until a line arrives on stdin. */
    static void hold(File dir) throws Exception {
        dir.mkdirs();
        try (RandomAccessFile raf = new RandomAccessFile(new File(dir, "keystore.lock"), "rw")) {
            java.nio.channels.FileLock l = raf.getChannel().lock();
            System.out.println("HELD"); System.out.flush();
            new BufferedReader(new InputStreamReader(System.in)).readLine();
            l.release();
        }
    }

    static void crossProcessLockRefusal() throws Exception {
        File base = fresh("xlock");
        File dir = ksDir(base);
        SoftwareKeyStore s = process(dir, new HostOps());
        aes("before", 128, "GCM", "NoPadding");
        byte[] stored = Files.readAllBytes(new File(dir, "keystore.db").toPath());
        Process h = child("hold", dir.getPath());
        BufferedReader hr = new BufferedReader(new InputStreamReader(h.getInputStream()));
        eq(hr.readLine(), "HELD", "another process holds the store lock");
        KeyStore k = ks();
        check(k.containsAlias("before"), "reads need no lock: still answered while another process holds it");
        long w = System.nanoTime();
        Throwable t = thrownT(() -> aes("during", 128, "GCM", "NoPadding"));
        long ms = (System.nanoTime() - w) / 1_000_000;
        check(t instanceof ProviderException && t.getCause() instanceof SoftwareKeyStore.StoreUnavailableException, "write while another process holds the lock: refused (" + t + ")");
        check(ms >= KeyStoreFile.LOCK_WAIT_MS - 100 && ms < KeyStoreFile.LOCK_WAIT_MS + 3000, "... after the bounded wait (" + ms + " ms), never blocking for good");
        check(Arrays.equals(Files.readAllBytes(new File(dir, "keystore.db").toPath()), stored) && !k.containsAlias("during"), "... and nothing written");
        h.getOutputStream().write('\n'); h.getOutputStream().flush();
        check(h.waitFor(20, TimeUnit.SECONDS), "holder released");
        aes("after", 128, "GCM", "NoPadding");
        check(k.containsAlias("after") && k.containsAlias("before"), "after release: written");
    }
}
'''

# Source audits: (what, file, regex that must match).
AUDITS = [
    ('installer: store dir mkdir 0700, existing dir chmod 0700', INST,
     r'Os\.mkdir\(dir\.getPath\(\), 0700\);\s*\} catch \(ErrnoException e\) \{\s*if \(e\.errno != OsConstants\.EEXIST\) throw e\.rethrowAsIOException\(\);\s*try \{\s*Os\.chmod\(dir\.getPath\(\), 0700\);'),
    ('installer: new files O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, mode 0600', INST,
     r'Os\.open\(file\.getPath\(\),\s*OsConstants\.O_WRONLY \| OsConstants\.O_CREAT \| OsConstants\.O_EXCL \| OsConstants\.O_CLOEXEC, 0600\);'),
    ('installer: chmodOwnerOnly is chmod 0600', INST, r'public void chmodOwnerOnly\(File file\) throws IOException \{\s*try \{\s*Os\.chmod\(file\.getPath\(\), 0600\);'),
    ('installer: rename(2) through Os, failure an IOException', INST, r'Os\.rename\(from\.getPath\(\), to\.getPath\(\)\);\s*\} catch \(ErrnoException e\) \{\s*throw e\.rethrowAsIOException\(\);'),
    ('installer: dir fsync opens O_RDONLY and fsyncs', INST, r'fd = Os\.open\(dir\.getPath\(\), OsConstants\.O_RDONLY, 0\);\s*Os\.fsync\(fd\);'),
    ('installer: pid is the process pid', INST, r'public int pid\(\) \{\s*return android\.os\.Process\.myPid\(\);'),
    ('installer: keys in <dataDir>/no_backup/oh_keystore', INST,
     r'NO_BACKUP = "no_backup";\s*static final String DIR = "oh_keystore";.*new File\(dataDir, NO_BACKUP\).*new KeyStoreFile\(new File\(noBackup, DIR\), OPS\)'),
    ('installer: memory-only store when there is no data dir, then install', INST,
     r'new SoftwareKeyStore\(file, SoftwareAndroidKeyStore\.LOG\);.*return SoftwareAndroidKeyStore\.install\(store\);'),
    ('bind hook: installAtBind(appInfo.dataDir) in ensureBindApplicationLocked, before bindApplication, never fatal', ASB,
     r'private static void ensureBindApplicationLocked\(.*AppLocaleOverride\.loadAtBind\(appInfo\.dataDir\);.*try \{\s*AdapterLog\.w\(TAG, "\[keystore\] " \+ adapter\.keystore\.AndroidKeyStoreInstaller\.installAtBind\(\s*appInfo\.dataDir\)\);\s*\} catch \(Throwable t\) \{.*appThread\.bindApplication\('),
    ('KeyInfo: insideSecureHardware false, enforcement false, SECURITY_LEVEL_SOFTWARE', PROV,
     r'return new KeyInfo\(key\.alias\(\),\s*false,\s*// insideSecureHardware.*m\.userAuthenticationType,\s*false,\s*// userAuthenticationRequirementEnforcedBySecureHardware.*KeyProperties\.SECURITY_LEVEL_SOFTWARE,\s*m\.maxUsageCount\);'),
    ('store file: never a blocking FileChannel.lock()', FILE, None),
    ('no hardware claim anywhere in adapter.keystore', None, None),
    ('no attestation extension (1.3.6.1.4.1.11129.2.1.17) built anywhere', None, None),
]


def audit(root):
    out = []
    for what, f, pat in AUDITS:
        if what == 'store file: never a blocking FileChannel.lock()':
            if re.search(r'\.lock\(\s*\)', (root / f).read_text().replace('mutex.lock()', '')) or 'getChannel().lock(' in (root / f).read_text():
                out.append('FAIL audit: %s' % what)
            continue
        if what == 'no hardware claim anywhere in adapter.keystore':
            for p in sorted((root / KS).glob('*.java')):
                t = p.read_text()
                if re.search(r'SECURITY_LEVEL_(TRUSTED_ENVIRONMENT|STRONGBOX)|true,\s*// insideSecureHardware', t):
                    out.append('FAIL audit: %s (%s)' % (what, p.name))
            continue
        if what.startswith('no attestation extension'):
            for p in sorted((root / KS).glob('*.java')):
                t = p.read_text()
                if '11129' in t or re.search(r'0x2b,\s*0x06,\s*0x01,\s*0x04,\s*0x01,\s*\(byte\)\s*0xd6', t):
                    out.append('FAIL audit: %s (%s)' % (what, p.name))
            continue
        if not re.search(pat, (root / f).read_text(), re.S):
            out.append('FAIL audit: %s' % what)
    # host stand-ins: every public member and constant exists in AOSP 17 (and in the repo's AdapterLog)
    base = aosp_base()
    members = 0
    for rel, src in FAKES.items():
        if rel == 'adapter/core/AdapterLog.java':
            target = (root / ADAPTER_LOG).read_text()
        elif base is None:
            continue
        else:
            target = (base / AOSP_SOURCES[rel]).read_text()
        for m in re.finditer(r'public (?:static |final |abstract )*[\w\[\]<>.]+ (\w+)\(', src):
            members += 1
            if not re.search(r'\b%s\s*\(' % re.escape(m.group(1)), target):
                out.append('FAIL audit stand-in %s: %s not in AOSP 17' % (rel, m.group(1)))
        for m in re.finditer(r'public static final (?:int|String) (\w+) = ([^;]+);', src):
            members += 1
            name, value = m.group(1), m.group(2).strip()
            t = re.search(r'\b%s\s*=\s*([^;]+);' % re.escape(name), target)
            got = t.group(1).strip() if t else None
            if got is not None and '// ' + value.lstrip('-') in target[t.start():t.end() + 12]:
                got = value   # KeymasterDefs: "ErrorCode.X; // -68"
            if got is None or (got != value and not (got.startswith('ErrorCode.') and ('// ' + value) in target[t.start():t.end() + 16])):
                out.append('FAIL audit stand-in %s: %s = %s, AOSP 17 has %s' % (rel, name, value, got))
    return out, members, base is not None


def run(root):
    fails, members, aosp = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        srcs = []
        for rel, text in FAKES.items():
            p = td / 'src' / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
            srcs.append(str(p))
        (td / 'src/adapter/keystore').mkdir(parents=True, exist_ok=True)
        for f in COMPILED:
            shutil.copy(root / f, td / 'src/adapter/keystore' / Path(f).name)
            srcs.append(str(td / 'src/adapter/keystore' / Path(f).name))
        (td / 'src/adapter/keystore/KeyStoreHostTest.java').write_text(TEST)
        srcs.append(str(td / 'src/adapter/keystore/KeyStoreHostTest.java'))
        r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-3000:]], 0, members, aosp
        try:
            r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.keystore.KeyStoreHostTest'],
                               capture_output=True, text=True, timeout=240)
        except subprocess.TimeoutExpired:
            return fails + ['FAIL java: no result in 240 s'], 0, members, aosp
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if not m:
            fails.append('FAIL java rc=%d %s %s' % (r.returncode, r.stdout[-1500:], r.stderr[-1500:]))
        return fails, (int(m.group(1)) if m else 0), members, aosp


MUTATIONS = [
    ('nested lock on the holding thread granted', FILE,
     '        if (mutex.isHeldByCurrentThread()) {\n            ops.warn("[keystore] store lock already held by this thread',
     '        if (false) {\n            ops.warn("[keystore] store lock already held by this thread'),
    ('lock wait not bounded by the deadline', FILE, '                final long left = deadline - io.nanoTime();',
     '                final long left = deadline - io.nanoTime() + 1_000_000_000L;'),
    ('in-process mutex keyed by the spelling of the path', FILE, '            return lockFile.getCanonicalPath();',
     '            return lockFile.getCanonicalPath() + lockFile.getPath().length();'),
    ('write without the lock', STORE, '        if (token == null) {\n            throw new StoreUnavailableException("keystore file lock not taken; nothing written");',
     '        if (false) {\n            throw new StoreUnavailableException("keystore file lock not taken; nothing written");'),
    ('write does not re-read the disk under the lock', STORE, '                byte[] bytes = mFile.read();\n                Map<String, Entry> decoded = null;',
     '                byte[] bytes = null;\n                Map<String, Entry> decoded = null;'),
    ('write starts from this process\'s cache', STORE, '                    current.putAll(decoded);', '                    current.putAll(mEntries);'),
    ('generation not advanced', STORE, 'byte[] out = encode(current, storeId, generation + 1);', 'byte[] out = encode(current, storeId, generation);'),
    ('reader keeps its cache whatever the header', STORE,
     '            if (header != null && mHeader != null && Arrays.equals(header, mHeader)) return mEntries;',
     '            if (mHeader != null) return mEntries;'),
    ('checksum not verified', STORE, '        if ((int) crc.getValue() != stored) throw new IOException("store checksum mismatch");', ''),
    ('corrupt store deleted instead of moved aside', FILE, '            ops.rename(f, aside);', '            f.delete();'),
    ('quarantine moves a store it did not read', FILE, '            if (now == null || !Arrays.equals(now, seen)) return false;', '            if (now == null) return false;'),
    ('temp file not created owner-only', FILE, '            try (OutputStream out = ops.createOwnerOnly(tmp)) {', '            try (OutputStream out = new java.io.FileOutputStream(tmp)) {'),
    ('lock file mode not set', FILE, '                    ops.chmodOwnerOnly(lockFile);', '                    if (lockFile.getName() == null) ops.chmodOwnerOnly(lockFile);'),
    ('rename not followed by a dir fsync', FILE, '            ops.rename(tmp, f);\n            try {\n                ops.fsyncDir(dir);',
     '            ops.rename(tmp, f);\n            try {\n                if (dir == null) ops.fsyncDir(dir);'),
    ('stale temp files not swept', FILE, '        removeStaleTemps();\n        try {', '        try {'),
    ('write not verified by read-back', FILE, '            if (tmp.exists() || !Arrays.equals(now, data)) {', '            if (tmp.exists()) {'),
    ('KeyInfo claims secure hardware', PROV, '                false,                                          // insideSecureHardware',
     '                true,                                           // insideSecureHardware'),
    ('KeyInfo claims TEE', PROV, '                KeyProperties.SECURITY_LEVEL_SOFTWARE,\n                m.maxUsageCount);',
     '                KeyProperties.SECURITY_LEVEL_SOFTWARE + 1,\n                m.maxUsageCount);'),
    ('attestation challenge ignored', PROV, '            if (spec.getAttestationChallenge() != null) {', '            if (false) {'),
    ('StrongBox secret key generated anyway', PROV, '            if (spec.isStrongBoxBacked()) {\n                throw new StrongBoxUnavailableException("Failed to generate key");',
     '            if (false) {\n                throw new StrongBoxUnavailableException("Failed to generate key");'),
    ('AndroidKeyStore not put back at AOSP\'s position', PROV, '            Security.insertProviderAt(new SoftwareAndroidKeyStore(), ksPos);',
     '            Security.addProvider(new SoftwareAndroidKeyStore());'),
    ('AOSP\'s BCWorkaround left in place', PROV, '            Security.removeProvider(BCWorkaround.NAME);\n            mirror = new BCWorkaround();',
     '            mirror = new BCWorkaround();'),
    ('mirror without the sources\' aliases', PROV, '                    if (origin != null) mirror(type, alias, origin);', ''),
    ('a store key accepted under another alias', PROV, '            assertCanReplace(alias, (SoftwareKeyStore.KsKey) key);', ''),
    ('ECB allowed with randomized encryption', PROV, '            if (KeyProperties.BLOCK_MODE_ECB.equalsIgnoreCase(b)) return b;', ''),
    ('HMAC digest not checked', PROV, '                    if (d.length != 1 || !mImpliedDigest.equalsIgnoreCase(d[0])) {', '                    if (false) {'),
    ('KeyInfo for keys not from the store', PROV, '            boolean ours = key instanceof SoftwareKeyStore.KsKey && key instanceof PrivateKey;',
     '            boolean ours = key instanceof PrivateKey;'),
    ('certificate serial ignored', CERT, '                integer(serial),', '                integer(BigInteger.ONE),'),
    ('UTCTime after 2049', CERT, '        boolean utc = y >= 1950 && y <= 2049;', '        boolean utc = true;'),
    ('entries read with a password check (getEntry default)', PROV,
     '        @Override\n        public KeyStore.Entry engineGetEntry(', '        public KeyStore.Entry engineGetEntryUnused('),
    ('alias not checked (F1)', STORE, '            checkAlias(alias);\n            this.alias = alias;', '            this.alias = alias;'),
    ('written bytes not read back before commit (F1)', STORE, '                    if (decode(out).size() != current.size()) throw new IOException("entry count differs");',
     '                    if (false && decode(out).size() != current.size()) throw new IOException("entry count differs");'),
    ('lone surrogates accepted (F1)', STORE, '        if (!new String(utf8, StandardCharsets.UTF_8).equals(alias)) {', '        if (false) {'),
    ('alias length unbounded (F1)', STORE, '        if (utf8.length > MAX_ALIAS_BYTES) {', '        if (false) {'),
    ('secret key material not randomized (M14)', STORE, '        (random != null ? random : mRandom).nextBytes(material);', ''),
    ('corrupt store overwritten when it cannot be moved aside (M10)', STORE,
     '                        if (!mFile.quarantine(bytes, System.currentTimeMillis())) {',
     '                        mFile.quarantine(bytes, System.currentTimeMillis()); if (false) {'),
    ('quarantine not logged (M11)', FILE, '            ops.error("[keystore] store failed its checksum; moved aside to " + aside.getName()', '            ops.warn("[keystore] moved aside to " + aside.getName()'),
    ('RSA NoPadding allowed with randomized encryption (F3 generate)', PROV, '            String none = indCpaPaddingViolation(spec.getPurposes(), spec.isRandomizedEncryptionRequired(),\n                    spec.getEncryptionPaddings());\n            if (none != null) {',
     '            String none = indCpaPaddingViolation(spec.getPurposes(), spec.isRandomizedEncryptionRequired(),\n                    spec.getEncryptionPaddings());\n            if (false) {'),
    ('RSA NoPadding import allowed with randomized encryption (F3 import)', PROV, '            String none = indCpaPaddingViolation(p.getPurposes(), p.isRandomizedEncryptionRequired(),\n                    p.getEncryptionPaddings());\n            if (none != null) {',
     '            String none = indCpaPaddingViolation(p.getPurposes(), p.isRandomizedEncryptionRequired(),\n                    p.getEncryptionPaddings());\n            if (false) {'),
    ('auth [PARTIAL] only at creation (F5)', PROV, '    static Key handOut(SoftwareKeyStore.Entry e) {\n        authNotEnforced(e.meta());', '    static Key handOut(SoftwareKeyStore.Entry e) {'),
    ('memory-only store when a write fails', STORE, '                if (!mFile.write(out)) {', '                if (!mFile.write(out) && false) {'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_keystore_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed, members, aosp = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AUDITS) + 1
    audit_fails = sum(1 for f in fails if f.startswith('FAIL audit'))
    print('stand-in members checked against %s: %d' % ('AOSP 17' if aosp else 'the repo only (no AOSP tree)', members))
    print('passed=%d failed=%d' % (passed + audit_checks - min(audit_fails, audit_checks), len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in COMPILED + (INST, ASB, ADAPTER_LOG):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _, _, _ = run(td)
                if f2 and f2[0].startswith('FAIL javac'):
                    # a mutant must be caught by behaviour or an audit, not by failing to compile
                    survived += 1
                    print('MUTATION COMPILE  %s  <- %s' % (name, f2[0].splitlines()[1][:110] if len(f2[0].splitlines()) > 1 else ''))
                    continue
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:110]) if f2 else ''))
        print('mutations: %d of %d killed, %d survived' % (len(MUTATIONS) - survived, len(MUTATIONS), survived))
        fails = fails + ['survivor'] * survived
    print('host_keystore_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
