package adapter.packagemanager;
import adapter.activity.D2OperationPermission;
import android.content.AttributionSourceState;
import android.os.Binder;
import android.permission.IPermissionChecker;

/** Direct synchronous D2 permission checks; unsupported attribution/app-op paths deny. */
public final class PermissionCheckerAdapter extends IPermissionChecker.Stub {
    private static final PermissionCheckerAdapter INSTANCE=new PermissionCheckerAdapter();
    private PermissionCheckerAdapter(){}
    public static PermissionCheckerAdapter getInstance(){return INSTANCE;}
    public int checkPermission(String permission,AttributionSourceState source,String message,
            boolean delivery,boolean start,boolean datasource,int op) {
        if(!adapter.core.GmsM403Flags.content()||source==null||permission==null||permission.isEmpty()
                ||source.uid!=Binder.getCallingUid()||source.pid!=Binder.getCallingPid()
                ||datasource||source.next!=null&&source.next.length!=0||op!=-1
                ||android.app.AppOpsManager.permissionToOpCode(permission)!=android.app.AppOpsManager.OP_NONE)return PERMISSION_HARD_DENIED;
        String peer=D2OperationPermission.authenticatedPackage();
        if(peer==null||!peer.equals(source.packageName))return PERMISSION_HARD_DENIED;
        return D2OperationPermission.check(source.uid,source.pid,permission,android.app.ActivityThread.currentPackageName())
                ==D2OperationPermission.Decision.GRANTED?PERMISSION_GRANTED:PERMISSION_HARD_DENIED;
    }
    public int checkOp(int op,AttributionSourceState source,String message,boolean delivery,boolean start){return PERMISSION_HARD_DENIED;}
    public void finishDataDelivery(int op,AttributionSourceState source,boolean datasource){
        if(op!=-1)throw new SecurityException("Unsupported app-op delivery tracking");
    }
}
