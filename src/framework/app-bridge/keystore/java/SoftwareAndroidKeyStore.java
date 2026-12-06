/*
 * SoftwareAndroidKeyStore.java
 *
 * The "AndroidKeyStore" JCA provider answered in the app process with software keys (R-ADP-068).
 *
 * Why: AOSP's zygote installs android.security.keystore2.AndroidKeyStoreProvider (ZygoteInit.warmUpJcaProviders),
 * whose every operation goes to the keystore2 system service.  There is no keystore2 on OH, so the first
 * KeyStore.containsAlias / getKey / KeyGenerator.generateKey threw IllegalStateException("Could not connect to
 * Keystore service") from KeyStore2.getService: six apps died on it (mercari, sthonore, usthing via
 * ExpoSecureStore, octopus energy, telegram, abema -- failure-classification-20261117 OTHER_SERVICE_MISSING
 * (keystore2)) and 105 of our packages log it.
 *
 * Source: westlake (ymote, a2hlab/westlake 61209fc, wl#28 and follow-ups)
 * framework/core/java/SoftwareAndroidKeyStore.java -- the same JCA names over software keys, installed per process
 * at bind (AppSchedulerBridge), plus an "AndroidKeyStoreBCWorkaround" provider that mirrors the installed providers'
 * Cipher / Signature / Mac / KeyAgreement.  Adapted (doc/design/sub-service/keystore_adapter_design_v3.html):
 *  - here the AOSP pair IS installed (our zygote is AOSP's), so install() replaces both providers in place, at their
 *    positions, instead of adding to an empty slot;
 *  - storage is SoftwareKeyStore / KeyStoreFile: shared safely by the app's processes (lock, re-read, atomic
 *    replace, checksum, owner-only files), not a per-process map written without a lock;
 *  - KeyInfo: SecretKeyFactory / KeyFactory("AndroidKeyStore").getKeySpec(key, KeyInfo.class) answer from the
 *    authorizations the key was created with, and say software (isInsideSecureHardware false, SECURITY_LEVEL_SOFTWARE);
 *  - KeyStore.setEntry with KeyProtection (import), StrongBox and attestation requests are answered as AOSP answers
 *    them on a device without StrongBox / attestation keys: StrongBoxUnavailableException, and ProviderException
 *    with KeyStoreException(KM_ERROR_ATTESTATION_KEYS_NOT_PROVISIONED).  No attestation chain is ever made up;
 *  - the self-signed certificate is built in java.* (SelfSignedCertificate), not with a @hide BouncyCastle class.
 *
 * Same choice as westlake ([PARTIAL], logged once): purposes, block modes, paddings, digests, validity dates, usage
 * counts and user authentication (setUserAuthenticationRequired) are recorded and reported in KeyInfo but not
 * enforced; key material lives in the app's data dir (no_backup), readable by the app's uid.
 */
package adapter.keystore;

import android.security.KeyPairGeneratorSpec;
import android.security.keymaster.KeymasterDefs;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyInfo;
import android.security.keystore.KeyProperties;
import android.security.keystore.KeyProtection;
import android.security.keystore.StrongBoxUnavailableException;

import adapter.core.AdapterLog;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.GeneralSecurityException;
import java.security.InvalidAlgorithmParameterException;
import java.security.InvalidKeyException;
import java.security.Key;
import java.security.KeyPair;
import java.security.KeyPairGeneratorSpi;
import java.security.KeyStore;
import java.security.KeyStoreException;
import java.security.KeyStoreSpi;
import java.security.PrivateKey;
import java.security.Provider;
import java.security.ProviderException;
import java.security.PublicKey;
import java.security.SecureRandom;
import java.security.Security;
import java.security.cert.Certificate;
import java.security.cert.X509Certificate;
import java.security.interfaces.ECKey;
import java.security.interfaces.ECPublicKey;
import java.security.interfaces.RSAKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.AlgorithmParameterSpec;
import java.security.spec.ECPublicKeySpec;
import java.security.spec.InvalidKeySpecException;
import java.security.spec.KeySpec;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.RSAPublicKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.function.Supplier;

import javax.crypto.KeyGeneratorSpi;
import javax.crypto.SecretKey;
import javax.crypto.SecretKeyFactorySpi;

public final class SoftwareAndroidKeyStore extends Provider {
    private static final long serialVersionUID = 1L;

    public static final String NAME = "AndroidKeyStore";
    static final String TAG = "OH_KeyStore";

    static final String[] SECRET_ALGORITHMS = {KeyProperties.KEY_ALGORITHM_AES, KeyProperties.KEY_ALGORITHM_HMAC_SHA1,
            KeyProperties.KEY_ALGORITHM_HMAC_SHA224, KeyProperties.KEY_ALGORITHM_HMAC_SHA256,
            KeyProperties.KEY_ALGORITHM_HMAC_SHA384, KeyProperties.KEY_ALGORITHM_HMAC_SHA512};
    static final String[] PAIR_ALGORITHMS = {KeyProperties.KEY_ALGORITHM_EC, KeyProperties.KEY_ALGORITHM_RSA};

    /** This process's store (set by install); a memory-only store when the process has no data dir. */
    private static volatile SoftwareKeyStore sStore;
    private static final Set<String> sOnce = new HashSet<>();

    static final SoftwareKeyStore.Log LOG = new SoftwareKeyStore.Log() {
        @Override
        public void warn(String message) {
            AdapterLog.w(TAG, message);
        }

        @Override
        public void error(String message) {
            AdapterLog.e(TAG, message);
        }
    };

    static void partialOnce(String key, String message) {
        synchronized (sOnce) {
            if (!sOnce.add(key)) return;
        }
        AdapterLog.partial(TAG, "keystore R-ADP-068 - " + message);
    }

    static SoftwareKeyStore store() {
        SoftwareKeyStore s = sStore;
        if (s == null) {
            synchronized (SoftwareAndroidKeyStore.class) {
                if (sStore == null) {
                    sStore = new SoftwareKeyStore(null, LOG);
                    partialOnce("memory", "no data dir for this process: keys kept in memory only, lost at exit");
                }
                s = sStore;
            }
        }
        return s;
    }

    /**
     * Put this provider and the BCWorkaround mirror in place of AOSP's keystore2 pair, at the same positions (AOSP
     * adds AndroidKeyStore last and inserts the workaround above "BC"); add them when absent.  Idempotent: a second
     * call only swaps the store.  Returns what was done, for the bind log.
     */
    public static synchronized String install(SoftwareKeyStore store) {
        sStore = store;
        Provider current = Security.getProvider(NAME);
        if (current instanceof SoftwareAndroidKeyStore) {
            return "already installed";
        }
        int ksPos = position(NAME);
        int waPos = position(BCWorkaround.NAME);
        String replaced = current == null ? "none" : current.getClass().getName();
        if (ksPos > 0) {
            Security.removeProvider(NAME);
            Security.insertProviderAt(new SoftwareAndroidKeyStore(), ksPos);
        } else {
            Security.addProvider(new SoftwareAndroidKeyStore());
        }
        BCWorkaround mirror;
        if (waPos > 0) {
            Security.removeProvider(BCWorkaround.NAME);
            mirror = new BCWorkaround();
            Security.insertProviderAt(mirror, waPos);
        } else {
            mirror = new BCWorkaround();
            int bc = position("BC");
            if (bc > 0) {
                Security.insertProviderAt(mirror, bc);
            } else {
                Security.addProvider(mirror);
            }
        }
        return "replaced " + replaced + " at position " + ksPos + ", " + BCWorkaround.NAME + " at " + waPos
                + " (mirrors " + mirror.getServices().size() + " operations); keys "
                + (store.persistent() ? "in the app's no_backup dir" : "in memory only");
    }

    /** 1-based position of a provider, 0 when not installed. */
    static int position(String name) {
        Provider[] all = Security.getProviders();
        for (int i = 0; i < all.length; i++) {
            if (name.equals(all[i].getName())) return i + 1;
        }
        return 0;
    }

    SoftwareAndroidKeyStore() {
        super(NAME, 1.0, "OH adapter software AndroidKeyStore (keys in app data, not hardware-backed)");
        service("KeyStore", NAME, Store::new);
        for (String a : SECRET_ALGORITHMS) {
            service("KeyGenerator", a, () -> new SecretKeyGenerator(a));
            service("SecretKeyFactory", a, () -> new SecretKeyFactory(a));
        }
        for (String a : PAIR_ALGORITHMS) {
            service("KeyPairGenerator", a, () -> new PairGenerator(a));
            service("KeyFactory", a, () -> new PairKeyFactory(a));
        }
    }

    private void service(String type, String algorithm, Supplier<Object> factory) {
        putService(new Service(this, type, algorithm, SoftwareAndroidKeyStore.class.getName() + "$" + type,
                null, null) {
            @Override
            public Object newInstance(Object parameter) {
                return factory.get();
            }
        });
    }

    /**
     * "AndroidKeyStoreBCWorkaround": AOSP's provider for operations on keystore keys, which apps name explicitly
     * (flutter_secure_storage: Cipher.getInstance(..., "AndroidKeyStoreBCWorkaround")).  These keys are ordinary
     * software keys the installed providers already operate on, so every Cipher / Signature / Mac / KeyAgreement
     * of the other providers (first provider wins per name, aliases included) is offered here and delegates to it
     * (westlake's BCWorkaround; the aliases are ours).
     */
    static final class BCWorkaround extends Provider {
        private static final long serialVersionUID = 1L;
        static final String NAME = "AndroidKeyStoreBCWorkaround";
        static final String[] TYPES = {"Cipher", "Signature", "Mac", "KeyAgreement"};

        BCWorkaround() {
            super(NAME, 1.0, "OH adapter: operations on software AndroidKeyStore keys, by the installed providers");
            for (Provider source : Security.getProviders()) {
                if (SoftwareKeyStore.isOwn(source)) continue;
                for (Service service : source.getServices()) {
                    if (wanted(service.getType())) mirror(service.getType(), service.getAlgorithm(), service);
                }
                for (String key : source.stringPropertyNames()) {
                    if (!key.startsWith("Alg.Alias.")) continue;
                    String rest = key.substring("Alg.Alias.".length());
                    int dot = rest.indexOf('.');
                    if (dot <= 0) continue;
                    String type = rest.substring(0, dot);
                    String alias = rest.substring(dot + 1);
                    Service origin = wanted(type) ? source.getService(type, alias) : null;
                    if (origin != null) mirror(type, alias, origin);
                }
            }
        }

        private static boolean wanted(String type) {
            for (String t : TYPES) if (t.equals(type)) return true;
            return false;
        }

        private void mirror(String type, String algorithm, final Service origin) {
            if (getService(type, algorithm) != null) return;
            putService(new Service(this, type, algorithm, origin.getClassName(), null, null) {
                @Override
                public Object newInstance(Object parameter) throws java.security.NoSuchAlgorithmException {
                    return origin.newInstance(parameter);
                }

                @Override
                public boolean supportsParameter(Object parameter) {
                    return origin.supportsParameter(parameter);
                }
            });
        }
    }

    // ---- authorizations -> Meta -> KeyInfo ---------------------------------------------------------------------

    static SoftwareKeyStore.Meta meta(KeyGenParameterSpec s) {
        SoftwareKeyStore.Meta m = new SoftwareKeyStore.Meta();
        m.origin = SoftwareKeyStore.ORIGIN_GENERATED;
        m.purposes = s.getPurposes();
        m.blockModes = s.getBlockModes();
        m.encryptionPaddings = s.getEncryptionPaddings();
        m.signaturePaddings = s.getSignaturePaddings();
        m.digests = s.isDigestsSpecified() ? s.getDigests() : new String[0];
        m.randomizedEncryptionRequired = s.isRandomizedEncryptionRequired();
        m.validityStart = s.getKeyValidityStart();
        m.originationEnd = s.getKeyValidityForOriginationEnd();
        m.consumptionEnd = s.getKeyValidityForConsumptionEnd();
        auth(m, s.isUserAuthenticationRequired(), s.getUserAuthenticationValidityDurationSeconds(),
                s.getUserAuthenticationType(), s.isUserAuthenticationValidWhileOnBody(),
                s.isInvalidatedByBiometricEnrollment());
        m.userConfirmationRequired = s.isUserConfirmationRequired();
        m.unlockedDeviceRequired = s.isUnlockedDeviceRequired();
        m.userPresenceRequired = s.isUserPresenceRequired();
        m.maxUsageCount = s.getMaxUsageCount();
        notEnforced(m);
        return m;
    }

    static SoftwareKeyStore.Meta meta(KeyProtection p) {
        SoftwareKeyStore.Meta m = new SoftwareKeyStore.Meta();
        m.origin = SoftwareKeyStore.ORIGIN_IMPORTED;
        m.purposes = p.getPurposes();
        m.blockModes = p.getBlockModes();
        m.encryptionPaddings = p.getEncryptionPaddings();
        m.signaturePaddings = p.getSignaturePaddings();
        m.digests = p.isDigestsSpecified() ? p.getDigests() : new String[0];
        m.randomizedEncryptionRequired = p.isRandomizedEncryptionRequired();
        m.validityStart = p.getKeyValidityStart();
        m.originationEnd = p.getKeyValidityForOriginationEnd();
        m.consumptionEnd = p.getKeyValidityForConsumptionEnd();
        auth(m, p.isUserAuthenticationRequired(), p.getUserAuthenticationValidityDurationSeconds(),
                p.getUserAuthenticationType(), p.isUserAuthenticationValidWhileOnBody(),
                p.isInvalidatedByBiometricEnrollment());
        m.userConfirmationRequired = p.isUserConfirmationRequired();
        m.unlockedDeviceRequired = p.isUnlockedDeviceRequired();
        m.userPresenceRequired = p.isUserPresenceRequired();
        m.maxUsageCount = p.getMaxUsageCount();
        notEnforced(m);
        return m;
    }

    private static void auth(SoftwareKeyStore.Meta m, boolean required, int seconds, int type, boolean onBody,
            boolean invalidated) {
        m.userAuthenticationRequired = required;
        m.userAuthenticationValiditySeconds = required ? seconds : 0;
        m.userAuthenticationType = required ? type : 0;
        m.userAuthenticationValidWhileOnBody = required && onBody;
        m.invalidatedByBiometricEnrollment = required && invalidated;
    }

    /** What westlake does not enforce either: logged once per kind, the key still works. */
    private static void notEnforced(SoftwareKeyStore.Meta m) {
        authNotEnforced(m);
        if (m.maxUsageCount != KeyProperties.UNRESTRICTED_USAGE_COUNT || m.validityStart != null
                || m.originationEnd != null || m.consumptionEnd != null) {
            partialOnce("limits", "key validity dates and usage counts are recorded (KeyInfo) but not enforced");
        }
        partialOnce("purposes", "software keys (not hardware-backed): purposes, block modes, paddings and digests"
                + " are recorded (KeyInfo) but not enforced by the Cipher / Signature / Mac providers -- a key works"
                + " in any block mode and accepts caller-provided IVs / nonces even when randomized encryption is"
                + " required");
    }

    /**
     * Logged once per process when a key that requires user authentication (confirmation, presence, unlocked
     * device) is created OR handed out: a later process that only uses a stored key logs it too (review F5).
     */
    static void authNotEnforced(SoftwareKeyStore.Meta m) {
        if (m != null && (m.userAuthenticationRequired || m.userConfirmationRequired || m.userPresenceRequired
                || m.unlockedDeviceRequired)) {
            partialOnce("auth", "user authentication / confirmation / presence / unlocked-device requirements are"
                    + " recorded (KeyInfo) but not enforced: the key is usable without them (westlake's choice)");
        }
    }

    /** Forget which [PARTIAL] lines were logged (host test: a fresh process). */
    static void resetPartialLogForTest() {
        synchronized (sOnce) {
            sOnce.clear();
        }
    }

    /** The entry's key for the app; notes the not-enforced authorizations it carries. */
    static Key handOut(SoftwareKeyStore.Entry e) {
        authNotEnforced(e.meta());
        return e.key();
    }

    /** KeyInfo for a key from this store: always software, never secure hardware. */
    static KeyInfo keyInfo(SoftwareKeyStore.KsKey key) {
        SoftwareKeyStore.Meta m = key.meta();
        if (m == null) throw new ProviderException("Key size not available");
        return new KeyInfo(key.alias(),
                false,                                          // insideSecureHardware
                m.origin,
                m.keySize,
                m.validityStart,
                m.originationEnd,
                m.consumptionEnd,
                m.purposes,
                m.encryptionPaddings,
                m.signaturePaddings,
                m.digests,
                m.blockModes,
                m.userAuthenticationRequired,
                m.userAuthenticationValiditySeconds,
                m.userAuthenticationType,
                false,                                          // userAuthenticationRequirementEnforcedBySecureHardware
                m.userAuthenticationValidWhileOnBody,
                m.unlockedDeviceRequired,
                m.userPresenceRequired,
                m.invalidatedByBiometricEnrollment,
                m.userConfirmationRequired,
                KeyProperties.SECURITY_LEVEL_SOFTWARE,
                m.maxUsageCount);
    }

    /** JCA HMAC algorithm -> the digest it implies (KeyProperties name), null for others. */
    static String hmacDigest(String algorithm) {
        switch (algorithm.toUpperCase(Locale.US)) {
            case "HMACSHA1": return KeyProperties.DIGEST_SHA1;
            case "HMACSHA224": return KeyProperties.DIGEST_SHA224;
            case "HMACSHA256": return KeyProperties.DIGEST_SHA256;
            case "HMACSHA384": return KeyProperties.DIGEST_SHA384;
            case "HMACSHA512": return KeyProperties.DIGEST_SHA512;
            default: return null;
        }
    }

    static int digestBits(String digest) {
        switch (digest) {
            case KeyProperties.DIGEST_SHA1: return 160;
            case KeyProperties.DIGEST_SHA224: return 224;
            case KeyProperties.DIGEST_SHA384: return 384;
            case KeyProperties.DIGEST_SHA512: return 512;
            default: return 256;
        }
    }

    /** The canonical JCA name of a secret key algorithm we hold, or null. */
    static String secretAlgorithm(String algorithm) {
        if (algorithm == null) return null;
        for (String a : SECRET_ALGORITHMS) if (a.equalsIgnoreCase(algorithm)) return a;
        return null;
    }

    /**
     * AOSP's IND-CPA rule for asymmetric keys (KeymasterUtils.isKeymasterPaddingSchemeIndCpaCompatibleWith-
     * AsymmetricCrypto): with PURPOSE_ENCRYPT and randomized encryption required, NoPadding is refused.
     */
    static String indCpaPaddingViolation(int purposes, boolean randomized, String[] paddings) {
        if ((purposes & KeyProperties.PURPOSE_ENCRYPT) == 0 || !randomized) return null;
        for (String p : paddings) {
            if (KeyProperties.ENCRYPTION_PADDING_NONE.equalsIgnoreCase(p)) return p;
        }
        return null;
    }

    /** AOSP's IND-CPA rule: with PURPOSE_ENCRYPT and randomized encryption required, ECB is refused. */
    static String indCpaViolation(int purposes, boolean randomized, String[] blockModes) {
        if ((purposes & KeyProperties.PURPOSE_ENCRYPT) == 0 || !randomized) return null;
        for (String b : blockModes) {
            if (KeyProperties.BLOCK_MODE_ECB.equalsIgnoreCase(b)) return b;
        }
        return null;
    }

    // ---- KeyStore("AndroidKeyStore") ---------------------------------------------------------------------------

    /** KeyStoreSpi: AndroidKeyStoreSpi's answers over the software store.  Entries take no password. */
    public static final class Store extends KeyStoreSpi {
        @Override
        public Key engineGetKey(String alias, char[] password) {
            SoftwareKeyStore.Entry e = store().get(alias);
            return e == null ? null : handOut(e);
        }

        @Override
        public Certificate[] engineGetCertificateChain(String alias) {
            SoftwareKeyStore.Entry e = store().get(alias);
            if (e == null || e.kind != SoftwareKeyStore.KIND_PRIVATE) return null;
            return e.chain();
        }

        @Override
        public Certificate engineGetCertificate(String alias) {
            SoftwareKeyStore.Entry e = store().get(alias);
            return e == null ? null : e.certificate();
        }

        @Override
        public Date engineGetCreationDate(String alias) {
            SoftwareKeyStore.Entry e = store().get(alias);
            return e == null ? null : new Date(e.created);
        }

        @Override
        public void engineSetKeyEntry(String alias, Key key, char[] password, Certificate[] chain)
                throws KeyStoreException {
            if (password != null && password.length > 0) {
                throw new KeyStoreException("entries cannot be protected with passwords");
            }
            if (key instanceof PrivateKey) {
                setPrivate(alias, (PrivateKey) key, chain, null);
            } else if (key instanceof SecretKey) {
                setSecret(alias, (SecretKey) key, null);
            } else {
                throw new KeyStoreException("Only PrivateKey and SecretKey are supported");
            }
        }

        @Override
        public void engineSetKeyEntry(String alias, byte[] key, Certificate[] chain) throws KeyStoreException {
            throw new KeyStoreException("Operation not supported because key encoding is unknown");
        }

        @Override
        public void engineSetCertificateEntry(String alias, Certificate cert) throws KeyStoreException {
            if (engineIsKeyEntry(alias)) {
                throw new KeyStoreException("Entry exists and is not a trusted certificate");
            }
            if (cert == null) throw new NullPointerException("cert == null");
            if (!(cert instanceof X509Certificate)) {
                throw new KeyStoreException("Couldn't insert certificate: not X.509");
            }
            try {
                SoftwareKeyStore st = store();
                st.put(st.newCertificateEntry(alias, (X509Certificate) cert));
            } catch (IOException | GeneralSecurityException e) {
                throw new KeyStoreException("Couldn't insert certificate.", e);
            }
        }

        @Override
        public void engineDeleteEntry(String alias) throws KeyStoreException {
            try {
                store().delete(alias);
            } catch (IOException | GeneralSecurityException e) {
                throw new KeyStoreException("Failed to delete entry: " + alias, e);
            }
        }

        @Override
        public Enumeration<String> engineAliases() {
            return Collections.enumeration(store().aliases());
        }

        @Override
        public boolean engineContainsAlias(String alias) {
            return store().get(alias) != null;
        }

        @Override
        public int engineSize() {
            return store().size();
        }

        @Override
        public boolean engineIsKeyEntry(String alias) {
            SoftwareKeyStore.Entry e = store().get(alias);
            return e != null && e.kind != SoftwareKeyStore.KIND_CERTIFICATE;
        }

        @Override
        public boolean engineIsCertificateEntry(String alias) {
            SoftwareKeyStore.Entry e = store().get(alias);
            return e != null && e.kind == SoftwareKeyStore.KIND_CERTIFICATE;
        }

        /** The key entry whose leaf is {@code cert} first, else a trusted certificate entry (AOSP's order). */
        @Override
        public String engineGetCertificateAlias(Certificate cert) {
            if (cert == null || !"X.509".equalsIgnoreCase(cert.getType())) return null;
            String caAlias = null;
            SoftwareKeyStore st = store();
            for (String alias : st.aliases()) {
                SoftwareKeyStore.Entry e = st.get(alias);
                if (e == null || e.certificate() == null || !e.certificate().equals(cert)) continue;
                if (e.kind == SoftwareKeyStore.KIND_PRIVATE) return alias;
                if (e.kind == SoftwareKeyStore.KIND_CERTIFICATE && caAlias == null) caAlias = alias;
            }
            return caAlias;
        }

        /** Any protection parameter (null included) reads the entry: AndroidKeyStore entries have no password. */
        @Override
        public KeyStore.Entry engineGetEntry(String alias, KeyStore.ProtectionParameter protection) {
            SoftwareKeyStore.Entry e = store().get(alias);
            if (e == null) return null;
            switch (e.kind) {
                case SoftwareKeyStore.KIND_SECRET:
                    return new KeyStore.SecretKeyEntry((SecretKey) handOut(e));
                case SoftwareKeyStore.KIND_PRIVATE:
                    return new KeyStore.PrivateKeyEntry((PrivateKey) handOut(e), e.chain());
                default:
                    return new KeyStore.TrustedCertificateEntry(e.certificate());
            }
        }

        @Override
        public void engineSetEntry(String alias, KeyStore.Entry entry, KeyStore.ProtectionParameter param)
                throws KeyStoreException {
            if (entry == null) throw new KeyStoreException("entry == null");
            if (entry instanceof KeyStore.TrustedCertificateEntry) {
                engineDeleteEntry(alias);
                engineSetCertificateEntry(alias, ((KeyStore.TrustedCertificateEntry) entry).getTrustedCertificate());
            } else if (entry instanceof KeyStore.PrivateKeyEntry) {
                KeyStore.PrivateKeyEntry p = (KeyStore.PrivateKeyEntry) entry;
                setPrivate(alias, p.getPrivateKey(), p.getCertificateChain(), param);
            } else if (entry instanceof KeyStore.SecretKeyEntry) {
                setSecret(alias, ((KeyStore.SecretKeyEntry) entry).getSecretKey(), param);
            } else {
                // WrappedKeyEntry (secure key import) needs secure hardware: there is none here.
                throw new KeyStoreException("Entry must be a PrivateKeyEntry, SecretKeyEntry or"
                        + " TrustedCertificateEntry; was " + entry);
            }
        }

        @Override
        public void engineStore(OutputStream stream, char[] password) {
            throw new UnsupportedOperationException("Can not serialize AndroidKeyStore to OutputStream");
        }

        @Override
        public void engineLoad(InputStream stream, char[] password) {
            if (stream != null) throw new IllegalArgumentException("InputStream not supported");
            if (password != null) throw new IllegalArgumentException("password not supported");
            store();
        }

        /**
         * null or AndroidKeyStoreLoadStoreParameter for the app's own namespace; the system namespaces (Wi-Fi,
         * keychain, ...) do not exist here.  The class is @hide and its getNamespace() package-private in AOSP 17,
         * so it is matched by name and read reflectively (this class is on the boot class path).
         */
        @Override
        public void engineLoad(KeyStore.LoadStoreParameter param) {
            if (param != null) {
                if (!LOAD_STORE_PARAMETER.equals(param.getClass().getName())) {
                    throw new IllegalArgumentException("Unsupported param type: " + param.getClass());
                }
                int ns = namespaceOf(param);
                if (ns != KeyProperties.NAMESPACE_APPLICATION) {
                    throw new IllegalArgumentException("Keystore namespace " + ns
                            + " not available: the software keystore holds the app's own keys only");
                }
            }
            store();
        }
    }

    static final String LOAD_STORE_PARAMETER = "android.security.keystore2.AndroidKeyStoreLoadStoreParameter";

    static int namespaceOf(KeyStore.LoadStoreParameter param) {
        try {
            java.lang.reflect.Method m = param.getClass().getDeclaredMethod("getNamespace");
            m.setAccessible(true);
            return (Integer) m.invoke(param);
        } catch (ReflectiveOperationException | RuntimeException e) {
            throw new IllegalArgumentException("Unreadable keystore namespace in " + param.getClass(), e);
        }
    }

    /** Can {@code alias} take a key that is already this store's (AOSP assertCanReplace)? */
    private static void assertCanReplace(String alias, SoftwareKeyStore.KsKey key) throws KeyStoreException {
        if (!alias.equals(key.alias())) {
            throw new KeyStoreException("Can only replace keys with same alias: " + alias + " != " + key.alias());
        }
    }

    static void setSecret(String alias, SecretKey key, KeyStore.ProtectionParameter param) throws KeyStoreException {
        if (param != null && !(param instanceof KeyProtection)) {
            throw new KeyStoreException("Unsupported protection parameter class: " + param.getClass().getName()
                    + ". Supported: " + KeyProtection.class.getName());
        }
        KeyProtection p = (KeyProtection) param;
        if (key instanceof SoftwareKeyStore.KsKey) {
            assertCanReplace(alias, (SoftwareKeyStore.KsKey) key);
            if (p != null) {
                throw new KeyStoreException("Modifying KeyStore-backed key using protection parameters not supported");
            }
            return;   // already stored under this alias
        }
        if (p == null) {
            throw new KeyStoreException("Protection parameters must be specified when importing a symmetric key");
        }
        String format = key.getFormat();
        if (format == null) {
            throw new KeyStoreException("Only secret keys that export their key material are supported");
        } else if (!"RAW".equals(format)) {
            throw new KeyStoreException("Unsupported secret key material export format: " + format);
        }
        byte[] material = key.getEncoded();
        if (material == null) {
            throw new KeyStoreException("Key did not export its key material despite supporting RAW format export");
        }
        String algorithm = secretAlgorithm(key.getAlgorithm());
        if (algorithm == null) {
            throw new KeyStoreException("Unsupported secret key algorithm: " + key.getAlgorithm());
        }
        if (p.isStrongBoxBacked()) {
            throw new KeyStoreException("Failed to import secret key.",
                    new StrongBoxUnavailableException("Failed to import key"));
        }
        SoftwareKeyStore.Meta m = meta(p);
        String implied = hmacDigest(algorithm);
        if (implied != null) {
            if (p.isDigestsSpecified() && (m.digests.length != 1 || !implied.equalsIgnoreCase(m.digests[0]))) {
                throw new KeyStoreException("Unsupported digests specification: " + Arrays.asList(m.digests)
                        + ". Only " + implied + " supported for HMAC key algorithm " + algorithm);
            }
            m.digests = new String[] {implied};
        } else if (material.length != 16 && material.length != 24 && material.length != 32) {
            throw new KeyStoreException("Failed to import secret key.",
                    new InvalidKeyException("Unsupported AES key size: " + material.length * 8));
        }
        String ecb = indCpaViolation(m.purposes, m.randomizedEncryptionRequired, m.blockModes);
        if (ecb != null) {
            throw new KeyStoreException("Randomized encryption (IND-CPA) required but may be violated by block mode: "
                    + ecb + ". See KeyProtection documentation.");
        }
        m.keySize = material.length * 8;
        try {
            SoftwareKeyStore st = store();
            st.put(st.newSecretEntry(alias, algorithm, material, m));
        } catch (IOException | GeneralSecurityException e) {
            throw new KeyStoreException("Failed to import secret key.", e);
        } finally {
            Arrays.fill(material, (byte) 0);
        }
    }

    /** AOSP getLegacyKeyProtectionParameter: what an import without KeyProtection is authorized for. */
    static SoftwareKeyStore.Meta legacyMeta(String algorithm) throws KeyStoreException {
        SoftwareKeyStore.Meta m = new SoftwareKeyStore.Meta();
        m.origin = SoftwareKeyStore.ORIGIN_IMPORTED;
        if (KeyProperties.KEY_ALGORITHM_EC.equalsIgnoreCase(algorithm)) {
            m.purposes = KeyProperties.PURPOSE_SIGN | KeyProperties.PURPOSE_VERIFY;
            m.digests = new String[] {KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_SHA1,
                    KeyProperties.DIGEST_SHA224, KeyProperties.DIGEST_SHA256, KeyProperties.DIGEST_SHA384,
                    KeyProperties.DIGEST_SHA512};
        } else if (KeyProperties.KEY_ALGORITHM_RSA.equalsIgnoreCase(algorithm)) {
            m.purposes = KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT | KeyProperties.PURPOSE_SIGN
                    | KeyProperties.PURPOSE_VERIFY;
            m.digests = new String[] {KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_MD5, KeyProperties.DIGEST_SHA1,
                    KeyProperties.DIGEST_SHA224, KeyProperties.DIGEST_SHA256, KeyProperties.DIGEST_SHA384,
                    KeyProperties.DIGEST_SHA512};
            m.encryptionPaddings = new String[] {KeyProperties.ENCRYPTION_PADDING_NONE,
                    KeyProperties.ENCRYPTION_PADDING_RSA_PKCS1, KeyProperties.ENCRYPTION_PADDING_RSA_OAEP};
            m.signaturePaddings = new String[] {KeyProperties.SIGNATURE_PADDING_RSA_PKCS1,
                    KeyProperties.SIGNATURE_PADDING_RSA_PSS};
            m.randomizedEncryptionRequired = false;
        } else {
            throw new KeyStoreException("Unsupported key algorithm: " + algorithm);
        }
        return m;
    }

    static void setPrivate(String alias, PrivateKey key, Certificate[] chain, KeyStore.ProtectionParameter param)
            throws KeyStoreException {
        boolean legacy = param == null || "android.security.KeyStoreParameter".equals(param.getClass().getName());
        if (!legacy && !(param instanceof KeyProtection)) {
            throw new KeyStoreException("Unsupported protection parameter class:" + param.getClass().getName()
                    + ". Supported: " + KeyProtection.class.getName() + ", android.security.KeyStoreParameter");
        }
        if (chain == null || chain.length == 0) {
            throw new KeyStoreException("Must supply at least one Certificate with PrivateKey");
        }
        X509Certificate[] x509 = new X509Certificate[chain.length];
        for (int i = 0; i < chain.length; i++) {
            if (!"X.509".equals(chain[i].getType()) || !(chain[i] instanceof X509Certificate)) {
                throw new KeyStoreException("Certificates must be in X.509 format: invalid cert #" + i);
            }
            x509[i] = (X509Certificate) chain[i];
        }
        SoftwareKeyStore st = store();
        if (key instanceof SoftwareKeyStore.KsKey) {
            // This store's key: only its certificate chain is replaced (AOSP updateSubcomponents).
            SoftwareKeyStore.KsKey ks = (SoftwareKeyStore.KsKey) key;
            assertCanReplace(alias, ks);
            try {
                st.put(st.newPrivateEntry(alias, key, x509, ks.meta()));
            } catch (IOException | GeneralSecurityException e) {
                throw new KeyStoreException("Failed to store certificate and certificate chain", e);
            }
            return;
        }
        String format = key.getFormat();
        if (format == null || !"PKCS#8".equals(format)) {
            throw new KeyStoreException("Unsupported private key export format: " + format
                    + ". Only private keys which export their key material in PKCS#8 format are supported.");
        }
        if (key.getEncoded() == null) throw new KeyStoreException("Private key did not export any key material");
        SoftwareKeyStore.Meta m;
        if (legacy) {
            m = legacyMeta(key.getAlgorithm());
        } else {
            KeyProtection p = (KeyProtection) param;
            if (p.isStrongBoxBacked()) {
                throw new KeyStoreException("Failed to store private key",
                        new StrongBoxUnavailableException("Failed to import key"));
            }
            if (!KeyProperties.KEY_ALGORITHM_EC.equalsIgnoreCase(key.getAlgorithm())
                    && !KeyProperties.KEY_ALGORITHM_RSA.equalsIgnoreCase(key.getAlgorithm())) {
                throw new KeyStoreException("Unsupported key algorithm: " + key.getAlgorithm());
            }
            String none = indCpaPaddingViolation(p.getPurposes(), p.isRandomizedEncryptionRequired(),
                    p.getEncryptionPaddings());
            if (none != null) {
                throw new KeyStoreException("Randomized encryption (IND-CPA) required but is violated by encryption"
                        + " padding mode: " + none + ". See KeyProtection documentation.");
            }
            m = meta(p);
        }
        m.keySize = key instanceof RSAKey ? ((RSAKey) key).getModulus().bitLength()
                : key instanceof ECKey ? ((ECKey) key).getParams().getCurve().getField().getFieldSize() : -1;
        try {
            st.put(st.newPrivateEntry(alias, key, x509, m));
        } catch (IOException | GeneralSecurityException e) {
            throw new KeyStoreException("Failed to store private key", e);
        }
    }

    // ---- KeyGenerator(AES | HmacSHA*, "AndroidKeyStore") --------------------------------------------------------

    public static final class SecretKeyGenerator extends KeyGeneratorSpi {
        private final String mAlgorithm;
        private final String mImpliedDigest;   // HMAC only
        private KeyGenParameterSpec mSpec;
        private SecureRandom mRandom;
        private int mBits;

        SecretKeyGenerator(String algorithm) {
            mAlgorithm = algorithm;
            mImpliedDigest = hmacDigest(algorithm);
        }

        @Override
        protected void engineInit(SecureRandom random) {
            throw new UnsupportedOperationException("Cannot initialize without a "
                    + KeyGenParameterSpec.class.getName() + " parameter");
        }

        @Override
        protected void engineInit(int keySize, SecureRandom random) {
            throw new UnsupportedOperationException("Cannot initialize without a "
                    + KeyGenParameterSpec.class.getName() + " parameter");
        }

        @Override
        protected void engineInit(AlgorithmParameterSpec params, SecureRandom random)
                throws InvalidAlgorithmParameterException {
            mSpec = null;
            if (!(params instanceof KeyGenParameterSpec)) {
                throw new InvalidAlgorithmParameterException("Cannot initialize without a "
                        + KeyGenParameterSpec.class.getName() + " parameter");
            }
            KeyGenParameterSpec spec = (KeyGenParameterSpec) params;
            if (spec.getKeystoreAlias() == null) {
                throw new InvalidAlgorithmParameterException("KeyStore entry alias not provided");
            }
            int bits = spec.getKeySize() != -1 ? spec.getKeySize()
                    : mImpliedDigest != null ? digestBits(mImpliedDigest) : 128;
            if (bits <= 0) {
                throw new InvalidAlgorithmParameterException("Key size must be positive: " + bits);
            } else if (bits % 8 != 0) {
                throw new InvalidAlgorithmParameterException("Key size must be a multiple of 8: " + bits);
            }
            if (spec.getSignaturePaddings().length > 0) {
                throw new InvalidAlgorithmParameterException(
                        "Signature paddings not supported for symmetric key algorithms");
            }
            String ecb = indCpaViolation(spec.getPurposes(), spec.isRandomizedEncryptionRequired(),
                    spec.getBlockModes());
            if (ecb != null) {
                throw new InvalidAlgorithmParameterException("Randomized encryption (IND-CPA) required but may be"
                        + " violated by block mode: " + ecb + ". See " + KeyGenParameterSpec.class.getName()
                        + " documentation.");
            }
            if (mImpliedDigest != null) {
                if (bits < 64 || bits > 512) {
                    throw new InvalidAlgorithmParameterException(
                            "HMAC key sizes must be within 64-512 bits, inclusive.");
                }
                if (spec.isDigestsSpecified()) {
                    String[] d = spec.getDigests();
                    if (d.length != 1 || !mImpliedDigest.equalsIgnoreCase(d[0])) {
                        throw new InvalidAlgorithmParameterException("Unsupported digests specification: "
                                + Arrays.asList(d) + ". Only " + mImpliedDigest
                                + " supported for this HMAC key algorithm");
                    }
                }
            }
            mSpec = spec;
            mBits = bits;
            mRandom = random;
        }

        @Override
        protected SecretKey engineGenerateKey() {
            KeyGenParameterSpec spec = mSpec;
            if (spec == null) throw new IllegalStateException("Not initialized");
            if (spec.isStrongBoxBacked()) {
                throw new StrongBoxUnavailableException("Failed to generate key");
            }
            if (mImpliedDigest == null && mBits != 128 && mBits != 192 && mBits != 256) {
                throw new ProviderException("Keystore key generation failed",
                        new InvalidAlgorithmParameterException("Unsupported AES key size: " + mBits));
            }
            SoftwareKeyStore.Meta m = meta(spec);
            m.keySize = mBits;
            if (mImpliedDigest != null) m.digests = new String[] {mImpliedDigest};
            try {
                SoftwareKeyStore.Entry e = store().generateSecret(spec.getKeystoreAlias(), mAlgorithm, mBits, m,
                        mRandom);
                return (SecretKey) e.key();
            } catch (IOException | GeneralSecurityException e) {
                throw new ProviderException("Keystore key generation failed", e);
            }
        }
    }

    // ---- KeyPairGenerator(EC | RSA, "AndroidKeyStore") ---------------------------------------------------------

    /**
     * The legacy KeyPairGeneratorSpec (API 18, deprecated in 23, still accepted by AOSP's provider), converted as
     * AOSP converts it: alias, size, algorithm parameters, certificate subject / serial / validity, and the
     * purposes a pair of its type gets there (westlake wl#28 follow-up: gitling generates its pair with one).
     */
    @SuppressWarnings("deprecation")
    static KeyGenParameterSpec fromLegacy(KeyPairGeneratorSpec legacy, String algorithm)
            throws InvalidAlgorithmParameterException {
        String type = legacy.getKeyType();
        if (type != null && !type.equalsIgnoreCase(algorithm)) {
            throw new InvalidAlgorithmParameterException("Key type " + type + " does not match " + algorithm);
        }
        try {
            int purposes = KeyProperties.PURPOSE_SIGN | KeyProperties.PURPOSE_VERIFY;
            KeyGenParameterSpec.Builder b;
            if (KeyProperties.KEY_ALGORITHM_RSA.equalsIgnoreCase(algorithm)) {
                purposes |= KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT;
                b = new KeyGenParameterSpec.Builder(legacy.getKeystoreAlias(), purposes);
                b.setDigests(KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_MD5, KeyProperties.DIGEST_SHA1,
                        KeyProperties.DIGEST_SHA224, KeyProperties.DIGEST_SHA256, KeyProperties.DIGEST_SHA384,
                        KeyProperties.DIGEST_SHA512);
                b.setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE,
                        KeyProperties.ENCRYPTION_PADDING_RSA_PKCS1, KeyProperties.ENCRYPTION_PADDING_RSA_OAEP);
                b.setSignaturePaddings(KeyProperties.SIGNATURE_PADDING_RSA_PKCS1,
                        KeyProperties.SIGNATURE_PADDING_RSA_PSS);
                b.setRandomizedEncryptionRequired(false);
            } else {
                b = new KeyGenParameterSpec.Builder(legacy.getKeystoreAlias(), purposes);
                b.setDigests(KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_SHA1, KeyProperties.DIGEST_SHA224,
                        KeyProperties.DIGEST_SHA256, KeyProperties.DIGEST_SHA384, KeyProperties.DIGEST_SHA512);
            }
            if (legacy.getKeySize() != -1) b.setKeySize(legacy.getKeySize());
            if (legacy.getAlgorithmParameterSpec() != null) b.setAlgorithmParameterSpec(legacy.getAlgorithmParameterSpec());
            b.setCertificateSubject(legacy.getSubjectDN());
            b.setCertificateSerialNumber(legacy.getSerialNumber());
            b.setCertificateNotBefore(legacy.getStartDate());
            b.setCertificateNotAfter(legacy.getEndDate());
            return b.build();
        } catch (NullPointerException | IllegalArgumentException e) {
            throw new InvalidAlgorithmParameterException(e);
        }
    }

    public static final class PairGenerator extends KeyPairGeneratorSpi {
        private final String mAlgorithm;
        private KeyGenParameterSpec mSpec;
        private AlgorithmParameterSpec mShape;
        private SecureRandom mRandom;

        PairGenerator(String algorithm) {
            mAlgorithm = algorithm;
        }

        @Override
        public void initialize(int keySize, SecureRandom random) {
            throw new IllegalArgumentException(KeyGenParameterSpec.class.getName() + " or "
                    + KeyPairGeneratorSpec.class.getName() + " required to initialize this KeyPairGenerator");
        }

        @Override
        @SuppressWarnings("deprecation")
        public void initialize(AlgorithmParameterSpec params, SecureRandom random)
                throws InvalidAlgorithmParameterException {
            mSpec = null;
            KeyGenParameterSpec spec;
            if (params instanceof KeyGenParameterSpec) {
                spec = (KeyGenParameterSpec) params;
            } else if (params instanceof KeyPairGeneratorSpec) {
                spec = fromLegacy((KeyPairGeneratorSpec) params, mAlgorithm);
            } else {
                throw new InvalidAlgorithmParameterException("Unsupported params class: "
                        + (params == null ? "null" : params.getClass().getName()) + ". Supported: "
                        + KeyGenParameterSpec.class.getName() + ", " + KeyPairGeneratorSpec.class.getName());
            }
            if (spec.getKeystoreAlias() == null) {
                throw new InvalidAlgorithmParameterException("KeyStore entry alias not provided");
            }
            if ((spec.getPurposes() & KeyProperties.PURPOSE_ATTEST_KEY) != 0
                    && spec.getPurposes() != KeyProperties.PURPOSE_ATTEST_KEY) {
                throw new InvalidAlgorithmParameterException(
                        "PURPOSE_ATTEST_KEY may not be specified with any other purposes");
            }
            if (spec.getAttestKeyAlias() != null && spec.getAttestationChallenge() == null) {
                throw new InvalidAlgorithmParameterException(
                        "AttestKey specified but no attestation challenge provided");
            }
            String none = indCpaPaddingViolation(spec.getPurposes(), spec.isRandomizedEncryptionRequired(),
                    spec.getEncryptionPaddings());
            if (none != null) {
                throw new InvalidAlgorithmParameterException("Randomized encryption (IND-CPA) required but may be"
                        + " violated by padding scheme: " + none + ". See " + KeyGenParameterSpec.class.getName()
                        + " documentation.");
            }
            mShape = SoftwareKeyStore.pairShape(mAlgorithm, spec.getKeySize(), spec.getAlgorithmParameterSpec());
            mSpec = spec;
            mRandom = random;
        }

        @Override
        public KeyPair generateKeyPair() {
            KeyGenParameterSpec spec = mSpec;
            if (spec == null) throw new IllegalStateException("Not initialized");
            if (spec.isStrongBoxBacked()) {
                throw new StrongBoxUnavailableException("Failed to generated key pair.",
                        new android.security.KeyStoreException(KeymasterDefs.KM_ERROR_HARDWARE_TYPE_UNAVAILABLE,
                                "No StrongBox available"));
            }
            if (spec.getAttestationChallenge() != null) {
                // A software key has nothing to attest it: answered as a device without attestation keys answers.
                AdapterLog.w(TAG, "[keystore] key attestation requested for " + spec.getKeystoreAlias()
                        + ": refused (software keystore, no attestation keys); nothing stored");
                throw new ProviderException("Failed to generate key pair.",
                        new android.security.KeyStoreException(KeymasterDefs.KM_ERROR_ATTESTATION_KEYS_NOT_PROVISIONED,
                                "attestation keys not provisioned: software keystore, no key attestation"));
            }
            try {
                return store().generatePair(spec.getKeystoreAlias(), mAlgorithm, mShape,
                        spec.getCertificateSubject(), spec.getCertificateSerialNumber(),
                        spec.getCertificateNotBefore(), spec.getCertificateNotAfter(), meta(spec), mRandom);
            } catch (IOException | GeneralSecurityException e) {
                throw new ProviderException("Failed to generate key pair.", e);
            }
        }
    }

    // ---- SecretKeyFactory / KeyFactory: KeyInfo ---------------------------------------------------------------

    public static final class SecretKeyFactory extends SecretKeyFactorySpi {
        private final String mAlgorithm;

        SecretKeyFactory(String algorithm) {
            mAlgorithm = algorithm;
        }

        @Override
        protected KeySpec engineGetKeySpec(SecretKey key, @SuppressWarnings("rawtypes") Class keySpecClass)
                throws InvalidKeySpecException {
            if (keySpecClass == null) throw new InvalidKeySpecException("keySpecClass == null");
            if (!(key instanceof SoftwareKeyStore.KsSecretKey)) {
                throw new InvalidKeySpecException("Only Android KeyStore secret keys supported: "
                        + (key != null ? key.getClass().getName() : "null"));
            }
            if (javax.crypto.spec.SecretKeySpec.class.isAssignableFrom(keySpecClass)) {
                throw new InvalidKeySpecException("Key material export of Android KeyStore keys is not supported");
            }
            if (!KeyInfo.class.equals(keySpecClass)) {
                throw new InvalidKeySpecException("Unsupported key spec: " + keySpecClass.getName());
            }
            return keyInfo((SoftwareKeyStore.KsKey) key);
        }

        @Override
        protected SecretKey engineGenerateSecret(KeySpec keySpec) throws InvalidKeySpecException {
            throw new InvalidKeySpecException("To generate secret key in Android Keystore, use KeyGenerator"
                    + " initialized with " + KeyGenParameterSpec.class.getName());
        }

        @Override
        protected SecretKey engineTranslateKey(SecretKey key) throws InvalidKeyException {
            if (key == null) throw new InvalidKeyException("key == null");
            if (!(key instanceof SoftwareKeyStore.KsSecretKey)) {
                throw new InvalidKeyException("To import a secret key into Android Keystore, use KeyStore.setEntry");
            }
            return key;
        }
    }

    public static final class PairKeyFactory extends java.security.KeyFactorySpi {
        private final String mAlgorithm;

        PairKeyFactory(String algorithm) {
            mAlgorithm = algorithm;
        }

        @Override
        @SuppressWarnings("unchecked")
        protected <T extends KeySpec> T engineGetKeySpec(Key key, Class<T> keySpecClass)
                throws InvalidKeySpecException {
            if (key == null) throw new InvalidKeySpecException("key == null");
            boolean ours = key instanceof SoftwareKeyStore.KsKey && key instanceof PrivateKey;
            if (!ours && !(key instanceof PublicKey)) {
                throw new InvalidKeySpecException("Unsupported key type: " + key.getClass().getName()
                        + ". This KeyFactory supports only Android Keystore asymmetric keys");
            }
            if (keySpecClass == null) throw new InvalidKeySpecException("keySpecClass == null");
            if (!mAlgorithm.equalsIgnoreCase(key.getAlgorithm())) {
                throw new InvalidKeySpecException("Unsupported key algorithm: " + key.getAlgorithm()
                        + ". Only " + mAlgorithm + " supported");
            }
            if (KeyInfo.class.equals(keySpecClass)) {
                if (!ours) {
                    throw new InvalidKeySpecException("Unsupported key type: " + key.getClass().getName()
                            + ". KeyInfo can be obtained only for Android Keystore private keys");
                }
                return (T) keyInfo((SoftwareKeyStore.KsKey) key);
            } else if (X509EncodedKeySpec.class.equals(keySpecClass)) {
                if (ours) {
                    throw new InvalidKeySpecException("Unsupported key type: " + key.getClass().getName()
                            + ". X509EncodedKeySpec can be obtained only for Android Keystore public keys");
                }
                return (T) new X509EncodedKeySpec(key.getEncoded());
            } else if (PKCS8EncodedKeySpec.class.equals(keySpecClass)) {
                throw new InvalidKeySpecException(ours
                        ? "Key material export of Android Keystore private keys is not supported"
                        : "Cannot export key material of public key in PKCS#8 format. Only X.509 format"
                                + " (X509EncodedKeySpec) supported for public keys.");
            } else if (RSAPublicKeySpec.class.equals(keySpecClass) && key instanceof RSAPublicKey) {
                RSAPublicKey k = (RSAPublicKey) key;
                return (T) new RSAPublicKeySpec(k.getModulus(), k.getPublicExponent());
            } else if (ECPublicKeySpec.class.equals(keySpecClass) && key instanceof ECPublicKey) {
                ECPublicKey k = (ECPublicKey) key;
                return (T) new ECPublicKeySpec(k.getW(), k.getParams());
            }
            throw new InvalidKeySpecException("Unsupported key spec: " + keySpecClass.getName());
        }

        @Override
        protected PrivateKey engineGeneratePrivate(KeySpec spec) throws InvalidKeySpecException {
            throw new InvalidKeySpecException("To generate a key pair in Android Keystore, use KeyPairGenerator"
                    + " initialized with " + KeyGenParameterSpec.class.getName());
        }

        @Override
        protected PublicKey engineGeneratePublic(KeySpec spec) throws InvalidKeySpecException {
            throw new InvalidKeySpecException("To generate a key pair in Android Keystore, use KeyPairGenerator"
                    + " initialized with " + KeyGenParameterSpec.class.getName());
        }

        @Override
        protected Key engineTranslateKey(Key key) throws InvalidKeyException {
            if (key == null) throw new InvalidKeyException("key == null");
            if (!(key instanceof SoftwareKeyStore.KsKey) && !(key instanceof PublicKey)) {
                throw new InvalidKeyException("To import a key into Android Keystore, use KeyStore.setEntry");
            }
            return key;
        }
    }
}
