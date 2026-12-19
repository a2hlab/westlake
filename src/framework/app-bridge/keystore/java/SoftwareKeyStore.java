/*
 * SoftwareKeyStore.java
 *
 * The per-app entries behind the software "AndroidKeyStore" JCA provider (R-ADP-068): secret keys, private keys with
 * their certificate chain, trusted certificates, each with the authorizations it was created with (what KeyInfo
 * reports).  No Android types -- java.* and javax.* only -- so tool/tests/host_keystore_test.py runs it unchanged.
 *
 * Source: westlake (ymote, a2hlab/westlake 61209fc) framework/core/java/SoftwareAndroidKeyStore.java keeps the
 * entries in a static map, reads its file once per process and rewrites it without a lock.  Changed here:
 *  - the store is shared by all processes of the app (per-app uid on OH): every write is lock -> re-read from disk
 *    -> apply -> atomic replace -> unlock (KeyStoreFile), so two processes never lose each other's keys, and a
 *    reader re-reads when the header (store id, generation) changed;
 *  - the file carries a checksum; a store that fails it is moved aside (kept) and the app starts over, as it would
 *    after keystore2 lost its keys -- never half-read;
 *  - each entry keeps its KeyGenParameterSpec / KeyProtection authorizations (Meta) for KeyInfo;
 *  - keys come back as KsKey objects carrying alias and Meta (the role AndroidKeyStoreKey plays in AOSP), so
 *    SecretKeyFactory / KeyFactory("AndroidKeyStore").getKeySpec(key, KeyInfo.class) can answer for them.
 *
 * Honest by design: the key material is software, in the app's own data dir, readable by the app's uid.  Nothing
 * here claims secure hardware; Meta has no "inside secure hardware" bit at all.
 */
package adapter.keystore;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.InvalidAlgorithmParameterException;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.PrivateKey;
import java.security.Provider;
import java.security.SecureRandom;
import java.security.Security;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.interfaces.ECPrivateKey;
import java.security.interfaces.RSAPrivateCrtKey;
import java.security.interfaces.RSAPrivateKey;
import java.security.spec.AlgorithmParameterSpec;
import java.security.spec.ECGenParameterSpec;
import java.security.spec.ECParameterSpec;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.RSAKeyGenParameterSpec;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.zip.CRC32;

import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import javax.security.auth.x500.X500Principal;

public final class SoftwareKeyStore {

    /** Logging (AdapterLog on the device). */
    public interface Log {
        void warn(String message);
        void error(String message);
    }

    /** A store write that did not happen: the lock was not taken, or the file was not replaced. */
    public static final class StoreUnavailableException extends IOException {
        private static final long serialVersionUID = 1L;

        StoreUnavailableException(String message) {
            super(message);
        }
    }

    public static final int KIND_SECRET = 1;
    public static final int KIND_PRIVATE = 2;
    public static final int KIND_CERTIFICATE = 3;

    /** KeyProperties.ORIGIN_* values. */
    public static final int ORIGIN_GENERATED = 1;
    public static final int ORIGIN_IMPORTED = 2;

    static final int MAGIC = 0x4f484b53;   // "OHKS"
    static final int VERSION = 1;
    /** magic, version, store id, generation. */
    static final int HEADER_LEN = 4 + 4 + 8 + 8;
    /** Upper bound on any length field read back (alias, key, certificate, list). */
    static final int MAX_FIELD = 1 << 20;
    /** Longest alias accepted (UTF-8 bytes).  keystore2 takes aliases far shorter than any app uses; the bound keeps
     *  every alias well inside what decode() reads back. */
    static final int MAX_ALIAS_BYTES = 4096;

    /**
     * An alias this store can write AND read back as the same string: not null, at most MAX_ALIAS_BYTES of UTF-8,
     * and round-tripping through UTF-8 (a lone surrogate encodes to '?', so "\uD800" and "\uDC00" would come back
     * as one duplicate alias and the reader would reject the whole store -- review F1 on #100).  A refused alias
     * is a KeyStoreException, which the provider surfaces as AOSP surfaces a keystore2 error (ProviderException /
     * KeyStoreException); nothing is written.
     */
    static void checkAlias(String alias) throws java.security.KeyStoreException {
        if (alias == null) throw new NullPointerException("alias == null");
        byte[] utf8 = alias.getBytes(StandardCharsets.UTF_8);
        if (utf8.length > MAX_ALIAS_BYTES) {
            throw new java.security.KeyStoreException("Invalid alias: " + utf8.length + " bytes of UTF-8, at most "
                    + MAX_ALIAS_BYTES + " supported");
        }
        if (!new String(utf8, StandardCharsets.UTF_8).equals(alias)) {
            throw new java.security.KeyStoreException("Invalid alias: not well-formed UTF-16 (unpaired surrogate)");
        }
    }

    /** Provider names this package installs; platform helpers never pick them (no recursion into ourselves). */
    static final String[] OWN_PROVIDERS = {"AndroidKeyStore", "AndroidKeyStoreBCWorkaround"};

    /** The authorizations an entry was created with (KeyGenParameterSpec / KeyProtection), as KeyInfo reports them. */
    public static final class Meta {
        public int origin = ORIGIN_GENERATED;
        public int keySize = -1;
        public int purposes;
        public String[] blockModes = new String[0];
        public String[] encryptionPaddings = new String[0];
        public String[] signaturePaddings = new String[0];
        public String[] digests = new String[0];
        public boolean randomizedEncryptionRequired = true;
        public Date validityStart;
        public Date originationEnd;
        public Date consumptionEnd;
        public boolean userAuthenticationRequired;
        public int userAuthenticationValiditySeconds;
        public int userAuthenticationType;
        public boolean userAuthenticationValidWhileOnBody;
        public boolean invalidatedByBiometricEnrollment;
        public boolean userConfirmationRequired;
        public boolean unlockedDeviceRequired;
        public boolean userPresenceRequired;
        public int maxUsageCount = -1;

        Meta copy() {
            Meta m = new Meta();
            m.origin = origin;
            m.keySize = keySize;
            m.purposes = purposes;
            m.blockModes = blockModes.clone();
            m.encryptionPaddings = encryptionPaddings.clone();
            m.signaturePaddings = signaturePaddings.clone();
            m.digests = digests.clone();
            m.randomizedEncryptionRequired = randomizedEncryptionRequired;
            m.validityStart = validityStart;
            m.originationEnd = originationEnd;
            m.consumptionEnd = consumptionEnd;
            m.userAuthenticationRequired = userAuthenticationRequired;
            m.userAuthenticationValiditySeconds = userAuthenticationValiditySeconds;
            m.userAuthenticationType = userAuthenticationType;
            m.userAuthenticationValidWhileOnBody = userAuthenticationValidWhileOnBody;
            m.invalidatedByBiometricEnrollment = invalidatedByBiometricEnrollment;
            m.userConfirmationRequired = userConfirmationRequired;
            m.unlockedDeviceRequired = unlockedDeviceRequired;
            m.userPresenceRequired = userPresenceRequired;
            m.maxUsageCount = maxUsageCount;
            return m;
        }
    }

    /** One entry.  Immutable once stored. */
    public static final class Entry {
        public final String alias;
        public final int kind;
        public final long created;
        /** Key algorithm (AES, HmacSHA256, RSA, EC); "" for a certificate entry. */
        public final String algorithm;
        final byte[] material;
        final X509Certificate[] chain;
        final Meta meta;
        final SecretKey secret;
        final PrivateKey privateKey;

        Entry(String alias, int kind, long created, String algorithm, byte[] material, X509Certificate[] chain,
                Meta meta) throws GeneralSecurityException {
            checkAlias(alias);
            this.alias = alias;
            this.kind = kind;
            this.created = created;
            this.algorithm = algorithm;
            this.material = material;
            this.chain = chain;
            this.meta = meta;
            if (kind == KIND_SECRET) {
                secret = new SecretKeySpec(material, algorithm);
                privateKey = null;
            } else if (kind == KIND_PRIVATE) {
                secret = null;
                privateKey = keyFactory(algorithm).generatePrivate(new PKCS8EncodedKeySpec(material));
                if (chain.length == 0) throw new GeneralSecurityException("private key entry without a certificate");
            } else if (kind == KIND_CERTIFICATE) {
                secret = null;
                privateKey = null;
                if (chain.length != 1) throw new GeneralSecurityException("certificate entry needs one certificate");
            } else {
                throw new GeneralSecurityException("unknown entry kind " + kind);
            }
        }

        /** A new key object for this entry (KsKey), or null for a certificate entry. */
        public java.security.Key key() {
            if (kind == KIND_SECRET) return new KsSecretKey(material, algorithm, alias, meta.copy());
            if (kind == KIND_PRIVATE) return wrapPrivate(privateKey, alias, meta.copy());
            return null;
        }

        public X509Certificate[] chain() {
            return chain.clone();
        }

        public X509Certificate certificate() {
            return chain.length == 0 ? null : chain[0];
        }

        public Meta meta() {
            return meta == null ? null : meta.copy();
        }
    }

    // ---- key objects ------------------------------------------------------------------------------------------

    /** What every key this store hands out carries: its alias and its authorizations. */
    public interface KsKey extends java.security.Key {
        String alias();
        Meta meta();
    }

    /** A secret key from the store: SecretKeySpec (so any provider's Cipher / Mac takes it) plus alias and Meta. */
    public static final class KsSecretKey extends SecretKeySpec implements KsKey {
        private static final long serialVersionUID = 1L;
        private final String mAlias;
        private final transient Meta mMeta;

        KsSecretKey(byte[] material, String algorithm, String alias, Meta meta) {
            super(material, algorithm);
            mAlias = alias;
            mMeta = meta;
        }

        @Override
        public String alias() {
            return mAlias;
        }

        @Override
        public Meta meta() {
            return mMeta == null ? null : mMeta.copy();
        }
    }

    static PrivateKey wrapPrivate(PrivateKey k, String alias, Meta meta) {
        if (k instanceof RSAPrivateCrtKey) return new KsRsaPrivateCrtKey((RSAPrivateCrtKey) k, alias, meta);
        if (k instanceof RSAPrivateKey) return new KsRsaPrivateKey((RSAPrivateKey) k, alias, meta);
        if (k instanceof ECPrivateKey) return new KsEcPrivateKey((ECPrivateKey) k, alias, meta);
        throw new IllegalArgumentException("unsupported private key " + k.getAlgorithm());
    }

    /** Base of the private key wrappers: PKCS#8 like the platform key, plus alias and Meta. */
    abstract static class KsPrivate implements PrivateKey, KsKey {
        private static final long serialVersionUID = 1L;
        final PrivateKey mKey;
        private final String mAlias;
        private final transient Meta mMeta;

        KsPrivate(PrivateKey key, String alias, Meta meta) {
            mKey = key;
            mAlias = alias;
            mMeta = meta;
        }

        @Override
        public String getAlgorithm() {
            return mKey.getAlgorithm();
        }

        @Override
        public String getFormat() {
            return mKey.getFormat();
        }

        @Override
        public byte[] getEncoded() {
            return mKey.getEncoded();
        }

        @Override
        public String alias() {
            return mAlias;
        }

        @Override
        public Meta meta() {
            return mMeta == null ? null : mMeta.copy();
        }

        @Override
        public boolean equals(Object o) {
            if (!(o instanceof PrivateKey)) return false;
            PrivateKey other = (PrivateKey) o;
            return getAlgorithm().equals(other.getAlgorithm()) && Arrays.equals(getEncoded(), other.getEncoded());
        }

        @Override
        public int hashCode() {
            return Arrays.hashCode(getEncoded());
        }
    }

    static final class KsRsaPrivateCrtKey extends KsPrivate implements RSAPrivateCrtKey {
        private static final long serialVersionUID = 1L;

        KsRsaPrivateCrtKey(RSAPrivateCrtKey k, String alias, Meta meta) {
            super(k, alias, meta);
        }

        private RSAPrivateCrtKey k() {
            return (RSAPrivateCrtKey) mKey;
        }

        @Override public BigInteger getModulus() { return k().getModulus(); }
        @Override public BigInteger getPrivateExponent() { return k().getPrivateExponent(); }
        @Override public BigInteger getPublicExponent() { return k().getPublicExponent(); }
        @Override public BigInteger getPrimeP() { return k().getPrimeP(); }
        @Override public BigInteger getPrimeQ() { return k().getPrimeQ(); }
        @Override public BigInteger getPrimeExponentP() { return k().getPrimeExponentP(); }
        @Override public BigInteger getPrimeExponentQ() { return k().getPrimeExponentQ(); }
        @Override public BigInteger getCrtCoefficient() { return k().getCrtCoefficient(); }
    }

    static final class KsRsaPrivateKey extends KsPrivate implements RSAPrivateKey {
        private static final long serialVersionUID = 1L;

        KsRsaPrivateKey(RSAPrivateKey k, String alias, Meta meta) {
            super(k, alias, meta);
        }

        @Override public BigInteger getModulus() { return ((RSAPrivateKey) mKey).getModulus(); }
        @Override public BigInteger getPrivateExponent() { return ((RSAPrivateKey) mKey).getPrivateExponent(); }
    }

    static final class KsEcPrivateKey extends KsPrivate implements ECPrivateKey {
        private static final long serialVersionUID = 1L;

        KsEcPrivateKey(ECPrivateKey k, String alias, Meta meta) {
            super(k, alias, meta);
        }

        @Override public BigInteger getS() { return ((ECPrivateKey) mKey).getS(); }
        @Override public ECParameterSpec getParams() { return ((ECPrivateKey) mKey).getParams(); }
    }

    /** The platform key under a KsPrivate (what the store encodes); other keys as they are. */
    static PrivateKey unwrap(PrivateKey k) {
        return k instanceof KsPrivate ? ((KsPrivate) k).mKey : k;
    }

    // ---- platform crypto, never our own providers -------------------------------------------------------------

    static boolean isOwn(Provider p) {
        for (String n : OWN_PROVIDERS) if (n.equals(p.getName())) return true;
        return false;
    }

    static Provider platformProvider(String type, String algorithm) throws GeneralSecurityException {
        for (Provider p : Security.getProviders()) {
            if (!isOwn(p) && p.getService(type, algorithm) != null) return p;
        }
        throw new java.security.NoSuchAlgorithmException("no platform " + type + " for " + algorithm);
    }

    static KeyFactory keyFactory(String algorithm) throws GeneralSecurityException {
        return KeyFactory.getInstance(algorithm, platformProvider("KeyFactory", algorithm));
    }

    static KeyPairGenerator keyPairGenerator(String algorithm) throws GeneralSecurityException {
        return KeyPairGenerator.getInstance(algorithm, platformProvider("KeyPairGenerator", algorithm));
    }

    // ---- the store --------------------------------------------------------------------------------------------

    private final KeyStoreFile mFile;       // null: this process has no data dir; entries live in memory only
    private final Log mLog;
    private final SecureRandom mRandom = new SecureRandom();
    private volatile Map<String, Entry> mEntries = new LinkedHashMap<>();   // published whole, never changed after
    private byte[] mHeader;                 // header of the store mEntries came from; null: none read
    private boolean mCorruptLogged;

    public SoftwareKeyStore(KeyStoreFile file, Log log) {
        mFile = file;
        mLog = log;
    }

    public boolean persistent() {
        return mFile != null;
    }

    /** The entries as the disk has them now (re-read when another process replaced the store). */
    private Map<String, Entry> view() {
        byte[] corrupt;
        String why;
        synchronized (this) {
            if (mFile == null) return mEntries;
            if (!mFile.storeFile().exists()) {
                mEntries = new LinkedHashMap<>();
                mHeader = null;
                return mEntries;
            }
            byte[] header = mFile.readHeader(HEADER_LEN);
            if (header != null && mHeader != null && Arrays.equals(header, mHeader)) return mEntries;
            byte[] bytes;
            try {
                bytes = mFile.read();
            } catch (IOException e) {
                mLog.warn("[keystore] store unreadable: " + e);
                return Collections.emptyMap();
            }
            if (bytes == null) {
                mEntries = new LinkedHashMap<>();
                mHeader = null;
                return mEntries;
            }
            try {
                mEntries = decode(bytes);
                mHeader = Arrays.copyOf(bytes, HEADER_LEN);
                mCorruptLogged = false;
                return mEntries;
            } catch (IOException | GeneralSecurityException | RuntimeException e) {
                corrupt = bytes;
                why = String.valueOf(e);
                mEntries = new LinkedHashMap<>();
                mHeader = null;
            }
        }
        // A store that fails its checksum: moved aside under the lock (taken without this object's monitor, the
        // order mutate uses: file lock, then monitor).  Until then this process sees no entries: none is readable.
        Object token = mFile.lock();
        if (token != null) {
            try {
                mFile.quarantine(corrupt, System.currentTimeMillis());
            } finally {
                mFile.unlock(token);
            }
        } else {
            synchronized (this) {
                if (!mCorruptLogged) mLog.error("[keystore] store unreadable (" + why + "); not moved aside: lock not taken");
                mCorruptLogged = true;
            }
        }
        return Collections.emptyMap();
    }

    /** A change to the entries; returns its result. */
    interface Change<T> {
        T apply(Map<String, Entry> entries) throws GeneralSecurityException;
    }

    /**
     * Lock, re-read the store from disk, apply, write, unlock.  Throws StoreUnavailableException when the lock is not
     * taken or the write does not verify: then nothing changed, in memory or on disk.
     */
    <T> T mutate(Change<T> change) throws IOException, GeneralSecurityException {
        if (mFile == null) {
            synchronized (this) {
                // copy on write: readers hold the published map without the monitor
                Map<String, Entry> copy = new LinkedHashMap<>(mEntries);
                T result = change.apply(copy);
                mEntries = copy;
                return result;
            }
        }
        Object token = mFile.lock();
        if (token == null) {
            throw new StoreUnavailableException("keystore file lock not taken; nothing written");
        }
        try {
            synchronized (this) {
                Map<String, Entry> current = new LinkedHashMap<>();
                long storeId;
                long generation = 0;
                byte[] bytes = mFile.read();
                Map<String, Entry> decoded = null;
                if (bytes != null) {
                    try {
                        decoded = decode(bytes);
                    } catch (IOException | GeneralSecurityException | RuntimeException e) {
                        if (!mFile.quarantine(bytes, System.currentTimeMillis())) {
                            throw new StoreUnavailableException("corrupt keystore file not moved aside: " + e);
                        }
                    }
                }
                if (decoded != null) {
                    current.putAll(decoded);
                    DataInputStream h = new DataInputStream(new ByteArrayInputStream(bytes, 8, 16));
                    storeId = h.readLong();
                    generation = h.readLong();
                } else {
                    storeId = mRandom.nextLong();
                }
                T result = change.apply(current);
                byte[] out = encode(current, storeId, generation + 1);
                try {
                    // Never commit bytes this reader would reject: that would quarantine every key on the next read.
                    if (decode(out).size() != current.size()) throw new IOException("entry count differs");
                } catch (IOException | GeneralSecurityException | RuntimeException e) {
                    throw new StoreUnavailableException("keystore file would not read back (" + e + "); nothing written");
                }
                if (!mFile.write(out)) {
                    throw new StoreUnavailableException("keystore file not replaced; nothing written");
                }
                mEntries = current;
                mHeader = Arrays.copyOf(out, HEADER_LEN);
                return result;
            }
        } finally {
            mFile.unlock(token);
        }
    }

    // ---- queries ----------------------------------------------------------------------------------------------

    public Entry get(String alias) {
        if (alias == null) throw new NullPointerException("alias == null");
        return view().get(alias);
    }

    public List<String> aliases() {
        return new ArrayList<>(view().keySet());
    }

    public int size() {
        return view().size();
    }

    // ---- changes ----------------------------------------------------------------------------------------------

    /** Store (replace) an entry. */
    public void put(final Entry e) throws IOException, GeneralSecurityException {
        mutate(entries -> {
            entries.remove(e.alias);
            entries.put(e.alias, e);
            return null;
        });
    }

    /** Delete; false when there was no such entry (nothing written then). */
    public boolean delete(final String alias) throws IOException, GeneralSecurityException {
        if (alias == null) throw new NullPointerException("alias == null");
        if (!view().containsKey(alias)) return false;
        return mutate(entries -> entries.remove(alias) != null);
    }

    public Entry newSecretEntry(String alias, String algorithm, byte[] material, Meta meta)
            throws GeneralSecurityException {
        return new Entry(alias, KIND_SECRET, System.currentTimeMillis(), algorithm, material.clone(),
                new X509Certificate[0], meta.copy());
    }

    public Entry newPrivateEntry(String alias, PrivateKey key, X509Certificate[] chain, Meta meta)
            throws GeneralSecurityException {
        PrivateKey platform = unwrap(key);
        byte[] pkcs8 = platform.getEncoded();
        if (pkcs8 == null) throw new GeneralSecurityException("Private key did not export any key material");
        return new Entry(alias, KIND_PRIVATE, System.currentTimeMillis(), platform.getAlgorithm(), pkcs8,
                chain.clone(), meta.copy());
    }

    public Entry newCertificateEntry(String alias, X509Certificate cert) throws GeneralSecurityException {
        return new Entry(alias, KIND_CERTIFICATE, System.currentTimeMillis(), "", new byte[0],
                new X509Certificate[] {cert}, null);
    }

    /** KeyGenerator: fresh random material of {@code bits}, stored under the alias (replacing any entry). */
    public Entry generateSecret(String alias, String algorithm, int bits, Meta meta, SecureRandom random)
            throws IOException, GeneralSecurityException {
        byte[] material = new byte[(bits + 7) / 8];
        (random != null ? random : mRandom).nextBytes(material);
        Entry e = newSecretEntry(alias, algorithm, material, meta);
        Arrays.fill(material, (byte) 0);
        put(e);
        return e;
    }

    /** EC curve names AOSP 17 accepts for P-curves (AndroidKeyStoreKeyPairGeneratorSpi), lower case -> size. */
    static final Map<String, Integer> EC_CURVES = new HashMap<>();
    static {
        EC_CURVES.put("p-224", 224);
        EC_CURVES.put("secp224r1", 224);
        EC_CURVES.put("p-256", 256);
        EC_CURVES.put("secp256r1", 256);
        EC_CURVES.put("prime256v1", 256);
        EC_CURVES.put("p-384", 384);
        EC_CURVES.put("secp384r1", 384);
        EC_CURVES.put("p-521", 521);
        EC_CURVES.put("secp521r1", 521);
    }

    static String curveFor(int bits) {
        switch (bits) {
            case 224: return "secp224r1";
            case 256: return "secp256r1";
            case 384: return "secp384r1";
            case 521: return "secp521r1";
            default: return null;
        }
    }

    /** The generator shape for {@code algorithm} from the spec's key size and AlgorithmParameterSpec (AOSP checks). */
    static AlgorithmParameterSpec pairShape(String algorithm, int keySize, AlgorithmParameterSpec spec)
            throws InvalidAlgorithmParameterException {
        if ("EC".equalsIgnoreCase(algorithm)) {
            int bits = keySize;
            String curve = null;
            if (spec instanceof ECGenParameterSpec) {
                curve = ((ECGenParameterSpec) spec).getName();
                Integer size = curve == null ? null : EC_CURVES.get(curve.toLowerCase(Locale.US));
                if (size == null) {
                    throw new InvalidAlgorithmParameterException("Unsupported EC curve name: " + curve
                            + ". Supported: " + new java.util.TreeSet<>(EC_CURVES.keySet()));
                }
                if (bits == -1) {
                    bits = size;
                } else if (bits != size) {
                    throw new InvalidAlgorithmParameterException("EC key size must match  between spec and "
                            + spec + ": " + bits + " vs " + size);
                }
            } else if (spec != null) {
                throw new InvalidAlgorithmParameterException("EC may only use ECGenParameterSpec");
            }
            if (bits == -1) bits = 256;
            String byBits = curveFor(bits);
            if (byBits == null) {
                throw new InvalidAlgorithmParameterException("Unsupported EC curve keysize: " + bits);
            }
            return new ECGenParameterSpec(byBits);
        }
        if ("RSA".equalsIgnoreCase(algorithm)) {
            int bits = keySize;
            BigInteger exponent = RSAKeyGenParameterSpec.F4;
            if (spec instanceof RSAKeyGenParameterSpec) {
                RSAKeyGenParameterSpec rsa = (RSAKeyGenParameterSpec) spec;
                if (bits == -1) {
                    bits = rsa.getKeysize();
                } else if (bits != rsa.getKeysize()) {
                    throw new InvalidAlgorithmParameterException("RSA key size must match  between spec and "
                            + spec + ": " + bits + " vs " + rsa.getKeysize());
                }
                exponent = rsa.getPublicExponent();
                if (exponent == null || exponent.signum() <= 0) {
                    throw new InvalidAlgorithmParameterException("RSA public exponent must be positive: " + exponent);
                }
                if (exponent.bitLength() > 64) {
                    throw new InvalidAlgorithmParameterException("Unsupported RSA public exponent: " + exponent
                            + ". Maximum supported value: " + BigInteger.ONE.shiftLeft(64).subtract(BigInteger.ONE));
                }
            } else if (spec != null) {
                throw new InvalidAlgorithmParameterException("RSA may only use RSAKeyGenParameterSpec");
            }
            if (bits == -1) bits = 2048;
            if (bits < 512 || bits > 8192) {
                throw new InvalidAlgorithmParameterException(
                        "RSA key size must be >= 512 and <= 8192: " + bits);
            }
            return new RSAKeyGenParameterSpec(bits, exponent);
        }
        throw new InvalidAlgorithmParameterException("Unsupported key algorithm: " + algorithm);
    }

    /** The bits a generated pair has (for Meta.keySize / KeyInfo.getKeySize). */
    static int shapeBits(AlgorithmParameterSpec shape) {
        if (shape instanceof RSAKeyGenParameterSpec) return ((RSAKeyGenParameterSpec) shape).getKeysize();
        Integer b = EC_CURVES.get(((ECGenParameterSpec) shape).getName());
        return b == null ? -1 : b;
    }

    /**
     * KeyPairGenerator: a platform-generated pair with its self-signed certificate, stored under the alias.  The
     * returned entry's key() is the private key; the certificate carries the public key.
     */
    public KeyPair generatePair(String alias, String algorithm, AlgorithmParameterSpec shape, X500Principal subject,
            BigInteger serial, Date notBefore, Date notAfter, Meta meta, SecureRandom random)
            throws IOException, GeneralSecurityException {
        KeyPairGenerator g = keyPairGenerator(algorithm);
        g.initialize(shape, random != null ? random : mRandom);
        KeyPair pair = g.generateKeyPair();
        X509Certificate cert = SelfSignedCertificate.create(pair.getPublic(), pair.getPrivate(), subject, serial,
                notBefore, notAfter);
        Meta m = meta.copy();
        m.keySize = shapeBits(shape);
        Entry e = newPrivateEntry(alias, pair.getPrivate(), new X509Certificate[] {cert}, m);
        put(e);
        return new KeyPair(pair.getPublic(), (PrivateKey) e.key());
    }

    // ---- codec ------------------------------------------------------------------------------------------------

    static byte[] encode(Map<String, Entry> entries, long storeId, long generation) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        DataOutputStream o = new DataOutputStream(b);
        o.writeInt(MAGIC);
        o.writeInt(VERSION);
        o.writeLong(storeId);
        o.writeLong(generation);
        o.writeInt(entries.size());
        for (Entry e : entries.values()) {
            writeString(o, e.alias);
            o.writeByte(e.kind);
            o.writeLong(e.created);
            writeString(o, e.algorithm);
            writeBytes(o, e.material);
            o.writeInt(e.chain.length);
            for (X509Certificate c : e.chain) {
                try {
                    writeBytes(o, c.getEncoded());
                } catch (java.security.cert.CertificateEncodingException ex) {
                    throw new IOException(ex);
                }
            }
            o.writeBoolean(e.meta != null);
            if (e.meta != null) writeMeta(o, e.meta);
        }
        o.flush();
        CRC32 crc = new CRC32();
        crc.update(b.toByteArray());
        o.writeInt((int) crc.getValue());
        o.flush();
        return b.toByteArray();
    }

    static Map<String, Entry> decode(byte[] bytes) throws IOException, GeneralSecurityException {
        if (bytes.length < HEADER_LEN + 8) throw new IOException("store too short: " + bytes.length);
        CRC32 crc = new CRC32();
        crc.update(bytes, 0, bytes.length - 4);
        int stored = ((bytes[bytes.length - 4] & 0xff) << 24) | ((bytes[bytes.length - 3] & 0xff) << 16)
                | ((bytes[bytes.length - 2] & 0xff) << 8) | (bytes[bytes.length - 1] & 0xff);
        if ((int) crc.getValue() != stored) throw new IOException("store checksum mismatch");
        DataInputStream in = new DataInputStream(new ByteArrayInputStream(bytes, 0, bytes.length - 4));
        if (in.readInt() != MAGIC) throw new IOException("not a keystore file");
        int version = in.readInt();
        if (version != VERSION) throw new IOException("unknown store version " + version);
        in.readLong();
        in.readLong();
        int count = in.readInt();
        if (count < 0 || count > MAX_FIELD) throw new IOException("bad entry count " + count);
        CertificateFactory x509 = CertificateFactory.getInstance("X.509");
        Map<String, Entry> out = new LinkedHashMap<>();
        for (int i = 0; i < count; i++) {
            String alias = readString(in);
            int kind = in.readByte();
            long created = in.readLong();
            String algorithm = readString(in);
            byte[] material = readBytes(in);
            int n = in.readInt();
            if (n < 0 || n > 64) throw new IOException("bad chain length " + n);
            X509Certificate[] chain = new X509Certificate[n];
            for (int c = 0; c < n; c++) {
                chain[c] = (X509Certificate) x509.generateCertificate(new ByteArrayInputStream(readBytes(in)));
            }
            Meta meta = in.readBoolean() ? readMeta(in) : null;
            if (kind != KIND_CERTIFICATE && meta == null) throw new IOException("key entry without authorizations");
            if (out.containsKey(alias)) throw new IOException("duplicate alias " + alias);
            out.put(alias, new Entry(alias, kind, created, algorithm, material, chain, meta));
        }
        if (in.available() != 0) throw new IOException("trailing bytes in store");
        return out;
    }

    private static void writeMeta(DataOutputStream o, Meta m) throws IOException {
        o.writeInt(m.origin);
        o.writeInt(m.keySize);
        o.writeInt(m.purposes);
        writeStrings(o, m.blockModes);
        writeStrings(o, m.encryptionPaddings);
        writeStrings(o, m.signaturePaddings);
        writeStrings(o, m.digests);
        o.writeBoolean(m.randomizedEncryptionRequired);
        writeDate(o, m.validityStart);
        writeDate(o, m.originationEnd);
        writeDate(o, m.consumptionEnd);
        o.writeBoolean(m.userAuthenticationRequired);
        o.writeInt(m.userAuthenticationValiditySeconds);
        o.writeInt(m.userAuthenticationType);
        o.writeBoolean(m.userAuthenticationValidWhileOnBody);
        o.writeBoolean(m.invalidatedByBiometricEnrollment);
        o.writeBoolean(m.userConfirmationRequired);
        o.writeBoolean(m.unlockedDeviceRequired);
        o.writeBoolean(m.userPresenceRequired);
        o.writeInt(m.maxUsageCount);
    }

    private static Meta readMeta(DataInputStream in) throws IOException {
        Meta m = new Meta();
        m.origin = in.readInt();
        m.keySize = in.readInt();
        m.purposes = in.readInt();
        m.blockModes = readStrings(in);
        m.encryptionPaddings = readStrings(in);
        m.signaturePaddings = readStrings(in);
        m.digests = readStrings(in);
        m.randomizedEncryptionRequired = in.readBoolean();
        m.validityStart = readDate(in);
        m.originationEnd = readDate(in);
        m.consumptionEnd = readDate(in);
        m.userAuthenticationRequired = in.readBoolean();
        m.userAuthenticationValiditySeconds = in.readInt();
        m.userAuthenticationType = in.readInt();
        m.userAuthenticationValidWhileOnBody = in.readBoolean();
        m.invalidatedByBiometricEnrollment = in.readBoolean();
        m.userConfirmationRequired = in.readBoolean();
        m.unlockedDeviceRequired = in.readBoolean();
        m.userPresenceRequired = in.readBoolean();
        m.maxUsageCount = in.readInt();
        return m;
    }

    private static void writeDate(DataOutputStream o, Date d) throws IOException {
        o.writeBoolean(d != null);
        if (d != null) o.writeLong(d.getTime());
    }

    private static Date readDate(DataInputStream in) throws IOException {
        return in.readBoolean() ? new Date(in.readLong()) : null;
    }

    private static void writeStrings(DataOutputStream o, String[] s) throws IOException {
        o.writeInt(s.length);
        for (String x : s) writeString(o, x);
    }

    private static String[] readStrings(DataInputStream in) throws IOException {
        int n = in.readInt();
        if (n < 0 || n > 64) throw new IOException("bad list length " + n);
        String[] s = new String[n];
        for (int i = 0; i < n; i++) s[i] = readString(in);
        return s;
    }

    private static void writeString(DataOutputStream o, String s) throws IOException {
        writeBytes(o, s.getBytes(StandardCharsets.UTF_8));
    }

    private static String readString(DataInputStream in) throws IOException {
        return new String(readBytes(in), StandardCharsets.UTF_8);
    }

    private static void writeBytes(DataOutputStream o, byte[] b) throws IOException {
        o.writeInt(b.length);
        o.write(b);
    }

    private static byte[] readBytes(DataInputStream in) throws IOException {
        int n = in.readInt();
        if (n < 0 || n > MAX_FIELD || n > in.available()) throw new IOException("bad field length " + n);
        byte[] b = new byte[n];
        in.readFully(b);
        return b;
    }
}
