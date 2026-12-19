    static native int readCount();
    static native void invertDisplay();

    static void checkSnapshot(Configuration config, int width, int height, int dpi, int rotation) {
        Rect bounds = config.windowConfiguration.getBounds();
        if (bounds.width != width || bounds.height != height || config.densityDpi != dpi
                || config.windowConfiguration.rotation != rotation
                || config.windowConfiguration.displayRotation != rotation) {
            throw new AssertionError("mixed display snapshot: " + bounds.width + "x" + bounds.height
                    + " @" + config.densityDpi + " rotation=" + config.windowConfiguration.rotation);
        }
    }

    public static void main(String[] args) throws RemoteException {
        System.load(args[0]);
        if (args.length > 1) {
            check(DisplayManagerAdapter.getInstance().getDisplayInfo(0) != null, "legacy registration failed");
            System.out.println("LEGACY_JNI_REGISTRATION_PASS");
            return;
        }
        WindowContextHost adapter = new WindowContextHost();
        Client first = new Client();
        check(adapter.attach(first, 2, 0), "initial native attach refused");
        checkSnapshot(first.configuration.configuration(), 1080, 2400, 480, 0);
        check(readCount() == 1, "initial attach made multiple OH reads");
        Client next = new Client();
        check(adapter.attach(next, 2, 0), "rotated native attach refused");
        checkSnapshot(next.configuration.configuration(), 2400, 1080, 400, 1);
        check(readCount() == 2, "rotated attach made multiple OH reads");
        invertDisplay();
        Client inverted = new Client();
        check(adapter.attach(inverted, 2, 0), "180-degree native attach refused");
        checkSnapshot(inverted.configuration.configuration(), 1080, 2400, 480, 2);
        check(readCount() == 3, "180-degree attach made multiple OH reads");
        adapter.detachWindowContext(inverted);
        adapter.detachWindowContext(first);
        adapter.detachWindowContext(next);
        check(!adapter.reparentWindowContextToDisplayArea(null, first, 0), "detached native token retained");
        System.out.println("JNI_WINDOWCONTEXT_SNAPSHOT_PASS");
    }
