/*
 * Copyright (c) 2026 OH-Adapter Project
 * Licensed under the Apache License, Version 2.0
 */

package adapter.contentprovider;

/**
 * Which answer ContentProviderRegistry.acquireProvider gives for an authority, decided from facts only (no Android
 * types, so host-testable: tool/tests/host_component_enabled_test.py).
 *
 * Order, after AOSP ContentProviderHelper.getContentProviderImpl / ComputerEngine.resolveContentProvider:
 *   1. a provider this process published               -> LOCAL (its holder)
 *   2. an own-app provider installed at bind            -> CAN_RUN_HERE (info-only holder, the client instantiates it)
 *   3. an authority the host package's manifest declares, not installed at bind:
 *        enabled now (e.g. setComponentEnabledSetting(ENABLED) at runtime)  -> CAN_RUN_HERE, as AOSP lets the
 *                                                          caller's process host it (canRunHere)
 *        disabled (android:enabled="false" or a DISABLED setting)         -> NONE: AOSP resolveContentProvider
 *                                                          returns null for it and the client gets a null provider
 *   4. anything else                                    -> OH_BRIDGE (an OH DataShare authority)
 *
 * Rule 3 is why a disabled own-app authority must never reach OH_BRIDGE: an own-app authority answered by a DataShare
 * bridge is a dead provider that ActivityThread caches per authority (Toutiao Mira PPMP retried every 200 ms until
 * LIFECYCLE_TIMEOUT, 2026-08-18), and AlipayGphone's disabled HMS UpdateProvider would otherwise land there.
 */
public final class ProviderAcquireDecision {
    public enum Answer { LOCAL, CAN_RUN_HERE, NONE, OH_BRIDGE }

    private ProviderAcquireDecision() {}

    /**
     * @param publishedLocal  this process published a live provider for the authority
     * @param installedAtBind the authority belongs to a provider installed in this process at bindApplication
     * @param declaredEnabled the host package's manifest declares the authority: TRUE enabled now, FALSE disabled;
     *                        null when the host package does not declare it
     */
    public static Answer decide(boolean publishedLocal, boolean installedAtBind, Boolean declaredEnabled) {
        if (publishedLocal) return Answer.LOCAL;
        if (installedAtBind) return Answer.CAN_RUN_HERE;
        if (declaredEnabled != null) return declaredEnabled ? Answer.CAN_RUN_HERE : Answer.NONE;
        return Answer.OH_BRIDGE;
    }
}
