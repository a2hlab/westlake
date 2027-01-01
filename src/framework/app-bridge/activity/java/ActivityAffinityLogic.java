/*
 * ActivityAffinityLogic.java
 *
 * Pure-JVM helpers for:
 *   1. Activity.finishAffinity() target selection (upstream commit 8f32498), matching AOSP
 *      ATMS ordering: walk downward from the caller through contiguous same-affinity
 *      activities, finishing lower ones first and the caller last, stopping at the first
 *      activity with a different affinity.
 *   2. URI log redaction (upstream commit b6361f3): strips query parameters, fragments,
 *      and credentials from URIs before logging so OAuth codes/tokens never enter hilog.
 */
package adapter.activity;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.function.Function;

public final class ActivityAffinityLogic {

    private ActivityAffinityLogic() {}

    /**
     * Select the ordered list of tokens to finish for {@code finishActivityAffinity(targetToken)}.
     *
     * @param stackBottomToTop live task tokens ordered from bottom (root) to top
     * @param targetToken      the calling Activity token
     * @param affinityOf       lookup returning an Activity's taskAffinity (or null)
     * @return ordered list of tokens to finish: matching lower activities top-down first,
     *         followed by {@code targetToken} itself last; empty only if {@code targetToken} is null
     */
    public static <T> List<T> selectAffinityTargets(
            List<T> stackBottomToTop,
            T targetToken,
            Function<T, String> affinityOf) {
        if (targetToken == null) return Collections.emptyList();
        if (stackBottomToTop == null || stackBottomToTop.isEmpty()) {
            return Collections.singletonList(targetToken);
        }
        int idx = stackBottomToTop.lastIndexOf(targetToken);
        if (idx < 0) {
            return Collections.singletonList(targetToken);
        }
        String targetAffinity = affinityOf != null ? affinityOf.apply(targetToken) : null;
        List<T> ordered = new ArrayList<>();
        if (targetAffinity != null && !targetAffinity.isEmpty()) {
            for (int i = idx - 1; i >= 0; i--) {
                T below = stackBottomToTop.get(i);
                if (below == null) break;
                String belowAffinity = affinityOf.apply(below);
                if (!targetAffinity.equals(belowAffinity)) {
                    break;
                }
                ordered.add(below);
            }
        }
        ordered.add(targetToken);
        return ordered;
    }

    /**
     * Redact sensitive query parameters, fragments, and userinfo from a URI string before
     * writing it to diagnostic logs (prevents leaking OAuth codes, tokens, or session keys).
     */
    public static String redactUriForLog(String rawUri) {
        if (rawUri == null) return "null";
        String s = rawUri.trim();
        if (s.isEmpty()) return "";
        int colon = s.indexOf(':');
        if (colon <= 0) return "<redacted>";
        String scheme = s.substring(0, colon);
        // Strip fragment and query first
        int cut = s.length();
        int q = s.indexOf('?', colon + 1);
        if (q >= 0 && q < cut) cut = q;
        int h = s.indexOf('#', colon + 1);
        if (h >= 0 && h < cut) cut = h;
        boolean hadRedactedTail = cut < s.length();
        String base = s.substring(0, cut);
        if (base.startsWith(scheme + "://")) {
            int authStart = colon + 3;
            int slash = base.indexOf('/', authStart);
            int authEnd = slash >= 0 ? slash : base.length();
            int at = base.indexOf('@', authStart);
            if (at >= authStart && at < authEnd) {
                base = base.substring(0, authStart) + "<redacted>@" + base.substring(at + 1);
            }
            return hadRedactedTail ? (base + "?<redacted>") : base;
        }
        // Opaque URI (e.g. mailto:, tel:, intent:, data:): keep only scheme
        return scheme + ":<redacted>";
    }
}
