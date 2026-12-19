package adapter.activity;

/** The dispatch fixtures have no on-device APK installation to open. */
final class D2GmsInstallation implements D2GmsColdstart.Installation {
    @Override
    public D2GmsColdstart.Proof open(D2ServiceRouter.App caller, int ownerUid) {
        throw new AssertionError("cold-start installation authority is outside this fixture");
    }
}
