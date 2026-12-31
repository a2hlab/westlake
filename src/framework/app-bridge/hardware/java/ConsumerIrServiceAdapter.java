/*
 * ConsumerIrServiceAdapter.java
 *
 * Route B in-process adapter for Context.CONSUMER_IR_SERVICE ("consumer_ir").
 * Serves an honest no-IR-emitter baseline so ConsumerIrManager is never null.
 */
package adapter.hardware;

import android.app.ActivityThread;
import android.hardware.IConsumerIrService;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.concurrent.atomic.AtomicBoolean;

public final class ConsumerIrServiceAdapter extends IConsumerIrService.Stub {
    private static final String TAG = "OH_ConsumerIr";
    private static final ConsumerIrServiceAdapter INSTANCE = new ConsumerIrServiceAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private ConsumerIrServiceAdapter() {}

    public static ConsumerIrServiceAdapter getInstance() {
        return INSTANCE;
    }

    private static void logNoEquivOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.noEquiv(TAG, "consumer_ir: no IR blaster hardware on target");
        }
    }

    @Override
    public boolean hasIrEmitter() throws RemoteException {
        logNoEquivOnce();
        return ConsumerIrLogic.hasIrEmitter();
    }

    @Override
    public void transmit(String packageName, int carrierFrequency, int[] pattern)
            throws RemoteException {
        ConsumerIrLogic.checkOwnPackage(packageName, ActivityThread.currentPackageName());
        ConsumerIrLogic.validateTransmitArgs(carrierFrequency, pattern);
        logNoEquivOnce();
    }

    @Override
    public int[] getCarrierFrequencies() throws RemoteException {
        logNoEquivOnce();
        return ConsumerIrLogic.getCarrierFrequencies();
    }
}
