/*
 * ViewTreeDumper.java
 *
 * ADR-0012-compliant Android ViewTree + AccessibilityNodeProvider dumper,
 * invoked exclusively through OH AbilityManagerService's privileged
 * IAbilityScheduler::DumpAbilityInfo (`aa dump -c -i <abilityRecordId>`).
 *
 * Emits lines compatible with westlake-harness's VT parser:
 *   VT ==== root[<i>] ====
 *   VT <ClassName> id=<resEntry|NO_ID> rect=[<x>,<y> <w>x<h>] c=<0|1> en=<0|1> itm=0 "<text>"
 *   VT ==== end ====
 *
 * When a root contains a virtual AccessibilityNodeProvider (e.g. Jetpack Compose
 * AndroidComposeView or Flutter), also traverses its AccessibilityNodeInfo tree
 * so Compose/Flutter buttons and labels are exposed without any /data/local/tmp
 * control file or cross-app IPC surface.
 */
package adapter.activity;

import android.content.res.Resources;
import android.graphics.Rect;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManagerGlobal;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityNodeProvider;
import android.widget.TextView;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public final class ViewTreeDumper {

    private static final String TAG = "OH_ViewTreeDump";
    private static final int MAX_LINES = 400;
    private static final int MAX_DEPTH = 48;
    private static final int MAX_TEXT_LEN = 120;
    private static final long MAIN_THREAD_TIMEOUT_MS = 800L;

    private ViewTreeDumper() {}

    /**
     * Collects a bounded ViewTree + Accessibility snapshot across all live
     * WindowManagerGlobal roots. Safe to call from an OH Binder thread.
     */
    public static String[] dumpActiveWindows() {
        final List<String> lines = new ArrayList<>();
        Runnable task = () -> collectAllRoots(lines);
        Looper main = Looper.getMainLooper();
        if (main == null || Looper.myLooper() == main) {
            task.run();
        } else {
            final CountDownLatch done = new CountDownLatch(1);
            new Handler(main).post(() -> {
                try {
                    task.run();
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "collectAllRoots threw: " + t);
                } finally {
                    done.countDown();
                }
            });
            try {
                if (!done.await(MAIN_THREAD_TIMEOUT_MS, TimeUnit.MILLISECONDS)) {
                    lines.add("VT ==== timeout ====");
                }
            } catch (InterruptedException ie) {
                Thread.currentThread().interrupt();
            }
        }
        return lines.toArray(new String[0]);
    }

    private static void collectAllRoots(List<String> out) {
        try {
            ArrayList<View> roots = WindowManagerGlobal.getInstance().getWindowViews();
            if (roots == null || roots.isEmpty()) {
                out.add("VT ==== empty ====");
                out.add("VT ==== end ====");
                return;
            }
            for (int i = 0; i < roots.size() && out.size() < MAX_LINES; i++) {
                View root = roots.get(i);
                if (root == null) continue;
                out.add("VT ==== root[" + i + "] ====");
                dumpView(root, out, 0);
            }
            out.add("VT ==== end ====");
        } catch (Throwable t) {
            AdapterLog.w(TAG, "collectAllRoots failed: " + t);
            out.add("VT ==== error: " + sanitizeText(String.valueOf(t)) + " ====");
            out.add("VT ==== end ====");
        }
    }

    static void dumpView(View view, List<String> out, int depth) {
        if (view == null || out.size() >= MAX_LINES || depth > MAX_DEPTH) return;
        if (view.getVisibility() != View.VISIBLE) return;

        int[] loc = new int[2];
        view.getLocationOnScreen(loc);
        int w = view.getWidth();
        int h = view.getHeight();
        String cls = view.getClass().getSimpleName();
        if (cls.isEmpty()) cls = view.getClass().getName();
        String idName = resolveIdName(view);
        String text = extractViewText(view);

        if (w > 0 && h > 0) {
            out.add(formatLine(cls, idName, loc[0], loc[1], w, h,
                    view.isClickable(), view.isEnabled(), text));
        }

        // Compose / Flutter / WebView expose virtual semantics via AccessibilityNodeProvider.
        AccessibilityNodeProvider provider = view.getAccessibilityNodeProvider();
        if (provider != null && out.size() < MAX_LINES) {
            dumpVirtualA11yRoot(provider, out);
        }

        if (view instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) view;
            int count = vg.getChildCount();
            for (int i = 0; i < count && out.size() < MAX_LINES; i++) {
                dumpView(vg.getChildAt(i), out, depth + 1);
            }
        }
    }

    private static void dumpVirtualA11yRoot(AccessibilityNodeProvider provider, List<String> out) {
        try {
            AccessibilityNodeInfo root = provider.createAccessibilityNodeInfo(
                    AccessibilityNodeProvider.HOST_VIEW_ID);
            if (root == null) return;
            Set<Integer> visited = new HashSet<>();
            visited.add(AccessibilityNodeProvider.HOST_VIEW_ID);
            dumpA11yNode(provider, root, out, visited, 0);
        } catch (Throwable ignored) {}
    }

    private static void dumpA11yNode(AccessibilityNodeProvider provider,
            AccessibilityNodeInfo node, List<String> out, Set<Integer> visited, int depth) {
        if (node == null || out.size() >= MAX_LINES || depth > MAX_DEPTH) return;
        try {
            if (node.isVisibleToUser()) {
                Rect r = new Rect();
                node.getBoundsInScreen(r);
                int w = r.width();
                int h = r.height();
                if (w > 0 && h > 0) {
                    CharSequence clsCs = node.getClassName();
                    String cls = clsCs != null ? simpleName(clsCs.toString()) : "A11yNode";
                    String resId = node.getViewIdResourceName();
                    String idName = (resId != null && !resId.isEmpty()) ? resId : "NO_ID";
                    String text = extractA11yText(node);
                    if (node.isClickable() || !text.isEmpty() || !"NO_ID".equals(idName)) {
                        out.add(formatLine(cls, idName, r.left, r.top, w, h,
                                node.isClickable(), node.isEnabled(), text));
                    }
                }
            }
            int childCount = node.getChildCount();
            for (int i = 0; i < childCount && out.size() < MAX_LINES; i++) {
                // In-process AccessibilityNodeInfo.getChild(i) returns null when no
                // IAccessibilityServiceConnection is bound (mConnectionId == UNDEFINED).
                // Resolve Jetpack Compose / Flutter virtual semantics children directly
                // through the view's AccessibilityNodeProvider using getChildId(i).
                AccessibilityNodeInfo child = null;
                int virtualId = AccessibilityNodeInfo.UNDEFINED_ITEM_ID;
                try {
                    long childId = node.getChildId(i);
                    virtualId = AccessibilityNodeInfo.getVirtualDescendantId(childId);
                } catch (Throwable ignored) {}
                if (virtualId != AccessibilityNodeInfo.UNDEFINED_ITEM_ID) {
                    if (!visited.add(virtualId)) continue;
                    child = provider.createAccessibilityNodeInfo(virtualId);
                }
                if (child == null) {
                    child = node.getChild(i);
                }
                if (child != null) {
                    dumpA11yNode(provider, child, out, visited, depth + 1);
                }
            }
        } catch (Throwable ignored) {
        } finally {
            try {
                node.recycle();
            } catch (Throwable ignored) {}
        }
    }

    static String formatLine(String cls, String idName, int x, int y, int w, int h,
            boolean clickable, boolean enabled, String text) {
        StringBuilder sb = new StringBuilder(96);
        sb.append("VT ")
          .append(cls)
          .append(" id=").append(idName)
          .append(" rect=[").append(x).append(',').append(y)
          .append(' ').append(w).append('x').append(h).append(']')
          .append(" c=").append(clickable ? '1' : '0')
          .append(" en=").append(enabled ? '1' : '0')
          .append(" itm=0");
        if (text != null && !text.isEmpty()) {
            sb.append(" \"").append(sanitizeText(text)).append('"');
        }
        return sb.toString();
    }

    static String sanitizeText(String raw) {
        if (raw == null) return "";
        String cleaned = raw.replace('\n', ' ').replace('\r', ' ').replace('"', '\'').trim();
        if (cleaned.length() > MAX_TEXT_LEN) {
            cleaned = cleaned.substring(0, MAX_TEXT_LEN);
        }
        return cleaned;
    }

    private static String simpleName(String fqcn) {
        int dot = fqcn.lastIndexOf('.');
        return dot >= 0 && dot + 1 < fqcn.length() ? fqcn.substring(dot + 1) : fqcn;
    }

    private static String resolveIdName(View v) {
        int id = v.getId();
        if (id == View.NO_ID || id == 0) return "NO_ID";
        try {
            Resources res = v.getResources();
            if (res != null) {
                return res.getResourceEntryName(id);
            }
        } catch (Throwable ignored) {}
        return "0x" + Integer.toHexString(id);
    }

    private static String extractViewText(View v) {
        if (v instanceof TextView) {
            CharSequence cs = ((TextView) v).getText();
            if (cs != null && cs.length() > 0) return cs.toString();
            CharSequence hint = ((TextView) v).getHint();
            if (hint != null && hint.length() > 0) return hint.toString();
        }
        CharSequence cd = v.getContentDescription();
        return cd != null ? cd.toString() : "";
    }

    private static String extractA11yText(AccessibilityNodeInfo node) {
        CharSequence t = node.getText();
        if (t != null && t.length() > 0) return t.toString();
        CharSequence cd = node.getContentDescription();
        return cd != null ? cd.toString() : "";
    }
}
