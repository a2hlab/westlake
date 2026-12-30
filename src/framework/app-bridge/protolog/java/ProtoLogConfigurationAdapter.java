package adapter.protolog;

import adapter.core.AdapterLog;
import android.os.IBinder;
import com.android.internal.protolog.IProtoLogClient;
import com.android.internal.protolog.IProtoLogConfigurationService;

/**
 * In-process AOSP 17 {@link IProtoLogConfigurationService} adapter for
 * {@code Context.PROTOLOG_CONFIGURATION_SERVICE} ({@code "protolog_configuration"}).
 */
public final class ProtoLogConfigurationAdapter extends IProtoLogConfigurationService.Stub {
    private static final String TAG = "ProtoLogConfigurationAdapter";
    private static volatile ProtoLogConfigurationAdapter sInstance;
    private static volatile boolean sLoggedPartial;

    private final ProtoLogConfigurationLogic mLogic = new ProtoLogConfigurationLogic();

    public static ProtoLogConfigurationAdapter getInstance() {
        ProtoLogConfigurationAdapter inst = sInstance;
        if (inst == null) {
            synchronized (ProtoLogConfigurationAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new ProtoLogConfigurationAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private ProtoLogConfigurationAdapter() {}

    private static IBinder clientKey(IProtoLogClient client) {
        return client == null ? null : client.asBinder();
    }

    private static void logPartialOnce() {
        if (!sLoggedPartial) {
            sLoggedPartial = true;
            AdapterLog.partial(TAG, "ProtoLog configuration service: in-process bounded tracking only");
        }
    }

    @Override
    public void registerClient(IProtoLogClient client, RegisterClientArgs args) {
        mLogic.registerClient(clientKey(client), args != null);
        logPartialOnce();
    }

    @Override
    public void registerGroups(IProtoLogClient client, RegisterGroupsArgs args) {
        mLogic.registerGroups(clientKey(client), args != null);
        logPartialOnce();
    }

    @Override
    public void unregisterClient(IProtoLogClient client) {
        mLogic.unregisterClient(clientKey(client));
    }
}
