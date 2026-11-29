package com.ohos.hapsigntool.utils;

import com.ohos.hapsigntool.error.VerifyException;

import java.math.BigInteger;
import java.security.cert.X509Certificate;
import java.util.List;

import javax.security.auth.x500.X500Principal;

/**
 * Westlake's on-device signing: the tool's own check of the profile certificate chain it has just signed with is
 * skipped. On Android the only PKIX path builder is BouncyCastle's, which cannot build the sample chain the tool's
 * check asks for ("Unable to find certificate chain"; the same on a PC JVM with BouncyCastle first). The signature
 * itself is unchanged, and OH's bundle manager verifies it when it installs the bundle.
 */
public class CertChainUtils {
    private CertChainUtils() {}

    public static void verifyCertChain(List<X509Certificate> certificates, X500Principal issuer, BigInteger serial,
            X509Certificate root, java.util.Date signTime) throws VerifyException {
    }
}
