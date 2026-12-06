package android.content;
import java.util.Map;
import java.util.Set;
public final class Intent {
    private String action;
    private ComponentName component;
    public Intent() {}
    public Intent(String value) { action = value; }
    public Intent setAction(String value) { action = value; return this; }
    public Intent setComponent(ComponentName value) { component = value; return this; }
    public Intent setPackage(String value) { return this; }
    public ComponentName getComponent() { return component; }
    public String getAction() { return action; }
    public Object getData() { return null; }
    public String getType() { return null; }
    public Intent getSelector() { return null; }
    public Object getClipData() { return null; }
    public Set<String> getCategories() { return null; }
    public Map<String, String> getExtras() { return null; }
}
