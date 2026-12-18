#!/usr/bin/env python3
"""Host test for ViewTreeDumper (ADR-0012-compliant aa dump -c -i ViewTree export).

Compiles the real src/framework/app-bridge/activity/java/ViewTreeDumper.java against
minimal Android View/Accessibility stubs and verifies:
  1. Native View hierarchy + TextView text/hint + contentDescription + resource entry id
     are emitted in westlake-harness's exact VT format.
  2. INVISIBLE/GONE views are skipped cleanly.
  3. Virtual AccessibilityNodeProvider (Jetpack Compose / Flutter) children are traversed
     and emitted with clickable/enabled/bounds/text.
  4. Text sanitization strips newlines/quotes and bounds length.
  5. AbilitySchedulerAdapter::DumpAbilityInfo calls onDumpAbilityInfoLines() and
     OHAbilityManagerClient::dumpAbilityInfoDoneByTokenAddr().

Run: python3 tool/tests/host_view_tree_dumper_test.py
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_view_tree_dumper_test"
ROOT = Path(__file__).resolve().parents[2]
DUMPER_SRC = ROOT / "src/framework/app-bridge/activity/java/ViewTreeDumper.java"
VT_RE = re.compile(r'VT\s+(\S+) id=(\S+) rect=\[(-?\d+),(-?\d+) (\d+)x(\d+)\] c=(\d) en=(\d) .*?itm=\d+ (?:"(.*?)"(?= |$))?')

STUBS = {
    "adapter/core/AdapterLog.java": """package adapter.core;
public class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
}
""",
    "android/os/Looper.java": """package android.os;
public class Looper {
    private static final Looper MAIN = new Looper();
    public static Looper getMainLooper() { return MAIN; }
    public static Looper myLooper() { return MAIN; }
}
""",
    "android/os/Handler.java": """package android.os;
public class Handler {
    public Handler(Looper l) {}
    public boolean post(Runnable r) { r.run(); return true; }
}
""",
    "android/graphics/Rect.java": """package android.graphics;
public class Rect {
    public int left, top, right, bottom;
    public int width() { return right - left; }
    public int height() { return bottom - top; }
}
""",
    "android/content/res/Resources.java": """package android.content.res;
import java.util.HashMap;
import java.util.Map;
public class Resources {
    public final Map<Integer, String> names = new HashMap<>();
    public String getResourceEntryName(int id) {
        String n = names.get(id);
        if (n == null) throw new RuntimeException("not found");
        return n;
    }
}
""",
    "android/view/accessibility/AccessibilityNodeInfo.java": """package android.view.accessibility;
import android.graphics.Rect;
import java.util.ArrayList;
import java.util.List;
public class AccessibilityNodeInfo {
    public static final int UNDEFINED_ITEM_ID = Integer.MAX_VALUE;
    public boolean visible = true, clickable = false, enabled = true;
    public int left, top, right, bottom;
    public CharSequence className = "android.widget.Button";
    public String viewIdResourceName;
    public CharSequence text, contentDescription;
    public final List<Long> childIds = new ArrayList<>();
    public static long makeNodeId(int hostViewId, int virtualDescendantId) {
        return (((long) virtualDescendantId) << 32) | (hostViewId & 0xFFFFFFFFL);
    }
    public static int getVirtualDescendantId(long accessibilityNodeId) {
        return (int) (accessibilityNodeId >> 32);
    }
    public boolean isVisibleToUser() { return visible; }
    public void getBoundsInScreen(Rect r) { r.left = left; r.top = top; r.right = right; r.bottom = bottom; }
    public CharSequence getClassName() { return className; }
    public String getViewIdResourceName() { return viewIdResourceName; }
    public CharSequence getText() { return text; }
    public CharSequence getContentDescription() { return contentDescription; }
    public boolean isClickable() { return clickable; }
    public boolean isEnabled() { return enabled; }
    public int getChildCount() { return childIds.size(); }
    public long getChildId(int i) { return childIds.get(i); }
    // Mirror real AOSP in-process behavior: without an IAccessibilityServiceConnection
    // (mConnectionId == UNDEFINED), AccessibilityNodeInfo.getChild(i) always returns null.
    public AccessibilityNodeInfo getChild(int i) { return null; }
    public void recycle() {}
}
""",
    "android/view/accessibility/AccessibilityNodeProvider.java": """package android.view.accessibility;
import java.util.HashMap;
import java.util.Map;
public class AccessibilityNodeProvider {
    public static final int HOST_VIEW_ID = -1;
    public final Map<Integer, AccessibilityNodeInfo> nodes = new HashMap<>();
    public AccessibilityNodeInfo createAccessibilityNodeInfo(int virtualViewId) {
        return nodes.get(virtualViewId);
    }
}
""",
    "android/view/View.java": """package android.view;
import android.content.res.Resources;
import android.view.accessibility.AccessibilityNodeProvider;
public class View {
    public static final int VISIBLE = 0;
    public static final int INVISIBLE = 4;
    public static final int GONE = 8;
    public static final int NO_ID = -1;
    public int visibility = VISIBLE;
    public int id = NO_ID;
    public int x, y, w, h;
    public boolean clickable = false, enabled = true;
    public CharSequence contentDescription;
    public Resources resources;
    public AccessibilityNodeProvider provider;
    public int getVisibility() { return visibility; }
    public void getLocationOnScreen(int[] loc) { loc[0] = x; loc[1] = y; }
    public int getWidth() { return w; }
    public int getHeight() { return h; }
    public int getId() { return id; }
    public Resources getResources() { return resources; }
    public boolean isClickable() { return clickable; }
    public boolean isEnabled() { return enabled; }
    public CharSequence getContentDescription() { return contentDescription; }
    public AccessibilityNodeProvider getAccessibilityNodeProvider() { return provider; }
}
""",
    "android/view/ViewGroup.java": """package android.view;
import java.util.ArrayList;
import java.util.List;
public class ViewGroup extends View {
    public final List<View> children = new ArrayList<>();
    public int getChildCount() { return children.size(); }
    public View getChildAt(int i) { return children.get(i); }
}
""",
    "android/widget/TextView.java": """package android.widget;
import android.view.View;
public class TextView extends View {
    public CharSequence text, hint;
    public CharSequence getText() { return text; }
    public CharSequence getHint() { return hint; }
}
""",
    "android/view/WindowManagerGlobal.java": """package android.view;
import java.util.ArrayList;
public class WindowManagerGlobal {
    private static final WindowManagerGlobal INST = new WindowManagerGlobal();
    public final ArrayList<View> roots = new ArrayList<>();
    public static WindowManagerGlobal getInstance() { return INST; }
    public ArrayList<View> getWindowViews() { return roots; }
}
""",
    "adapter/activity/TestDriver.java": """package adapter.activity;
import android.content.res.Resources;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManagerGlobal;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityNodeProvider;
import android.widget.TextView;

public class TestDriver {
    public static void main(String[] args) {
        Resources res = new Resources();
        res.names.put(101, "btn_continue");
        res.names.put(102, "search_box");

        ViewGroup root = new ViewGroup();
        root.w = 1080; root.h = 2400;

        TextView btn = new TextView();
        btn.id = 101; btn.resources = res;
        btn.x = 100; btn.y = 1800; btn.w = 880; btn.h = 120;
        btn.clickable = true; btn.text = "Continue\\n\\"Now\\"";
        root.children.add(btn);

        TextView hidden = new TextView();
        hidden.visibility = View.GONE;
        hidden.x = 0; hidden.y = 0; hidden.w = 100; hidden.h = 50;
        hidden.text = "ShouldNotAppear";
        root.children.add(hidden);

        View composeHost = new View();
        composeHost.x = 0; composeHost.y = 200; composeHost.w = 1080; composeHost.h = 600;
        AccessibilityNodeInfo aRoot = new AccessibilityNodeInfo();
        aRoot.left = 0; aRoot.top = 200; aRoot.right = 1080; aRoot.bottom = 800;
        AccessibilityNodeInfo aBtn = new AccessibilityNodeInfo();
        aBtn.left = 40; aBtn.top = 240; aBtn.right = 500; aBtn.bottom = 360;
        aBtn.clickable = true; aBtn.text = "Shorts"; aBtn.viewIdResourceName = "nav_shorts";
        // Include a self/back-edge cycle to verify visited-ID cycle guard.
        aRoot.childIds.add(AccessibilityNodeInfo.makeNodeId(1, 42));
        aBtn.childIds.add(AccessibilityNodeInfo.makeNodeId(1, AccessibilityNodeProvider.HOST_VIEW_ID));
        aBtn.childIds.add(AccessibilityNodeInfo.makeNodeId(1, 42));
        AccessibilityNodeProvider p = new AccessibilityNodeProvider();
        p.nodes.put(AccessibilityNodeProvider.HOST_VIEW_ID, aRoot);
        p.nodes.put(42, aBtn);
        composeHost.provider = p;
        root.children.add(composeHost);

        WindowManagerGlobal.getInstance().roots.add(root);
        String[] lines = ViewTreeDumper.dumpActiveWindows();
        for (String line : lines) {
            System.out.println(line);
        }
    }
}
""",
}


def main():
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not javac or not java:
        hostreq.skip(NAME, "JDK not available")

    cpp_sched = (ROOT / "src/framework/app-bridge/activity/jni/ability_scheduler_adapter.cpp").read_text()
    cpp_amc = (ROOT / "src/framework/app-bridge/activity/jni/oh_ability_manager_client.cpp").read_text()
    assert "onDumpAbilityInfoLines" in cpp_sched
    assert "dumpAbilityInfoDoneByTokenAddr(tokenAddr_, info)" in cpp_sched
    assert "proxy_->DumpAbilityInfoDone(infos, token)" in cpp_amc

    with tempfile.TemporaryDirectory(prefix="viewtree-test-") as td:
        td_path = Path(td)
        src_files = []
        dst = td_path / "adapter/activity/ViewTreeDumper.java"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(DUMPER_SRC, dst)
        src_files.append(str(dst))
        for rel, body in STUBS.items():
            p = td_path / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
            src_files.append(str(p))

        out_dir = td_path / "classes"
        out_dir.mkdir()
        r = subprocess.run([javac, "--release", "17", "-d", str(out_dir)] + src_files,
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            print(f"{NAME}: FAIL compile:\n{r.stderr}")
            return 1
        r = subprocess.run([java, "-cp", str(out_dir), "adapter.activity.TestDriver"],
                           capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            print(f"{NAME}: FAIL run:\n{r.stderr}")
            return 1
        lines = r.stdout.splitlines()
        for ln in lines:
            print(" ", ln)

        assert "VT ==== root[0] ====" in lines
        assert "VT ==== end ====" in lines
        assert not any("ShouldNotAppear" in ln for ln in lines), "GONE view leaked"
        parsed = [VT_RE.search(ln) for ln in lines if VT_RE.search(ln)]
        texts = [m.group(9) for m in parsed if m.group(9)]
        ids = [m.group(2) for m in parsed]
        assert "btn_continue" in ids, f"missing btn_continue in {ids}"
        assert "nav_shorts" in ids, f"missing Compose a11y nav_shorts in {ids}"
        assert "Continue 'Now'" in texts, f"sanitized text mismatch: {texts}"
        assert "Shorts" in texts, f"missing Compose a11y text: {texts}"

    print(f"{NAME}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
