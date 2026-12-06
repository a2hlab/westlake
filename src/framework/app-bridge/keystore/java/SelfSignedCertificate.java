/*
 * SelfSignedCertificate.java
 *
 * The X.509 v3 certificate a generated key pair carries (R-ADP-068).  AOSP's AndroidKeyStore returns, for a pair
 * generated without an attestation challenge, a one-certificate chain: subject = issuer = the spec's certificate
 * subject (KeyGenParameterSpec default "CN=Fake"), the spec's serial (default 1) and validity (default 1970-01-01 .. 2048-01-01), the
 * pair's public key, no extensions.  KeyMint signs it with the new key itself when the key may sign.
 *
 * westlake's SoftwareAndroidKeyStore builds it with the device's internal BouncyCastle (X509V3CertificateGenerator,
 * deprecated); this builds the DER directly (java.* only), so the same code runs in the app process and in the host
 * test, and nothing depends on a @hide BouncyCastle class.  Signed by the key itself: SHA256withRSA for RSA,
 * SHA256withECDSA for EC (as KeyMint does).
 */
package adapter.keystore;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.math.BigInteger;
import java.security.GeneralSecurityException;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.Signature;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

import javax.security.auth.x500.X500Principal;

final class SelfSignedCertificate {

    /** sha256WithRSAEncryption 1.2.840.113549.1.1.11 (parameters NULL). */
    private static final byte[] OID_SHA256_RSA = {0x2a, (byte) 0x86, 0x48, (byte) 0x86, (byte) 0xf7, 0x0d, 0x01, 0x01, 0x0b};
    /** ecdsa-with-SHA256 1.2.840.10045.4.3.2 (parameters absent). */
    private static final byte[] OID_SHA256_ECDSA = {0x2a, (byte) 0x86, 0x48, (byte) 0xce, 0x3d, 0x04, 0x03, 0x02};

    private SelfSignedCertificate() {
    }

    static X509Certificate create(PublicKey publicKey, PrivateKey signer, X500Principal subject, BigInteger serial,
            Date notBefore, Date notAfter) throws GeneralSecurityException {
        boolean ec = "EC".equalsIgnoreCase(publicKey.getAlgorithm());
        byte[] algId = ec ? seq(oid(OID_SHA256_ECDSA)) : seq(oid(OID_SHA256_RSA), new byte[] {0x05, 0x00});
        byte[] name = subject.getEncoded();
        byte[] tbs = seq(
                tlv(0xa0, integer(BigInteger.valueOf(2))),          // [0] EXPLICIT version v3
                integer(serial),
                algId,
                name,                                                // issuer = subject
                seq(time(notBefore), time(notAfter)),
                name,
                publicKey.getEncoded());                             // SubjectPublicKeyInfo
        Signature s = Signature.getInstance(ec ? "SHA256withECDSA" : "SHA256withRSA");
        s.initSign(signer);
        s.update(tbs);
        byte[] sig = s.sign();
        byte[] bits = new byte[sig.length + 1];                      // BIT STRING: 0 unused bits
        System.arraycopy(sig, 0, bits, 1, sig.length);
        byte[] der = seq(tbs, algId, tlv(0x03, bits));
        return (X509Certificate) CertificateFactory.getInstance("X.509")
                .generateCertificate(new ByteArrayInputStream(der));
    }

    /** RFC 5280 4.1.2.5: UTCTime through 2049, GeneralizedTime from 2050. */
    static byte[] time(Date d) {
        SimpleDateFormat year = new SimpleDateFormat("yyyy", Locale.US);
        year.setTimeZone(TimeZone.getTimeZone("UTC"));
        int y = Integer.parseInt(year.format(d));
        boolean utc = y >= 1950 && y <= 2049;
        SimpleDateFormat f = new SimpleDateFormat(utc ? "yyMMddHHmmss'Z'" : "yyyyMMddHHmmss'Z'", Locale.US);
        f.setTimeZone(TimeZone.getTimeZone("UTC"));
        return tlv(utc ? 0x17 : 0x18, f.format(d).getBytes(java.nio.charset.StandardCharsets.US_ASCII));
    }

    static byte[] integer(BigInteger v) {
        return tlv(0x02, v.toByteArray());
    }

    static byte[] oid(byte[] body) {
        return tlv(0x06, body);
    }

    static byte[] seq(byte[]... parts) {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (byte[] p : parts) b.write(p, 0, p.length);
        return tlv(0x30, b.toByteArray());
    }

    static byte[] tlv(int tag, byte[] value) {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.write(tag);
        int n = value.length;
        if (n < 0x80) {
            b.write(n);
        } else {
            int bytes = n > 0xffffff ? 4 : n > 0xffff ? 3 : n > 0xff ? 2 : 1;
            b.write(0x80 | bytes);
            for (int i = bytes - 1; i >= 0; i--) b.write((n >>> (8 * i)) & 0xff);
        }
        b.write(value, 0, n);
        return b.toByteArray();
    }
}
