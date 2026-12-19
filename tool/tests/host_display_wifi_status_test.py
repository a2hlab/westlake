#!/usr/bin/env python3
"""Host test of DisplayManagerAdapter.getWifiDisplayStatus (R-ADP-058).

AOSP 17 DisplayManagerService.getWifiDisplayStatusInternal (:1832-1838) answers new WifiDisplayStatus() when there is no
WifiDisplayAdapter (config_enableWifiDisplay false, as on this device): FEATURE_STATE_UNAVAILABLE, not scanning, not
connected, no displays (WifiDisplayStatus.java:101-104).  It never answers null; MediaRouter.<init> ->
updateWifiDisplayStatus calls getFeatureState() on it (MediaRouter.java:1487), which is where Play Movies died.

The adapter needs the real framework (the jar build compiles it), so this is a source audit of the exact AIDL method:
its body must be exactly `return new android.hardware.display.WifiDisplayStatus();` (the no-argument constructor, the
AOSP default) and nothing else in the class may answer WifiDisplayStatus with null.
--selftest-mutations applies MUTATIONS one at a time to a copy; each must make this test fail.
Run: python3 tool/tests/host_display_wifi_status_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
DMA = 'src/framework/app-bridge/window/java/DisplayManagerAdapter.java'


def body_of(src, name):
    m = re.search(r'@Override\s+public [\w.<>\[\] ]+ %s\(\)\s*' % name, src)
    if not m:
        return None
    body = src[m.end():]
    depth, i = 0, body.index('{')
    for j in range(i, len(body)):
        depth += {'{': 1, '}': -1}.get(body[j], 0)
        if depth == 0:
            return body[i:j + 1]


def check(root):
    out = []
    src = (root / DMA).read_text()
    b = body_of(src, 'getWifiDisplayStatus')
    if b is None:
        return ['FAIL getWifiDisplayStatus not overridden']
    if not re.fullmatch(r'\{\s*return new android\.hardware\.display\.WifiDisplayStatus\(\);\s*\}', b):
        out.append('FAIL getWifiDisplayStatus body must be the AOSP default new WifiDisplayStatus(): %s' % b.strip()[:120])
    if not re.search(r'@Override\s+public android\.hardware\.display\.WifiDisplayStatus getWifiDisplayStatus\(\)', src):
        out.append('FAIL getWifiDisplayStatus signature changed')
    if re.search(r'WifiDisplayStatus\s+\w+\([^)]*\)\s*\{\s*return null;', src):
        out.append('FAIL a WifiDisplayStatus method answers null')
    return out


MUTATIONS = [
    ('null again', 'return new android.hardware.display.WifiDisplayStatus();', 'return null;'),
    ('feature state ENABLED', 'return new android.hardware.display.WifiDisplayStatus();',
     'return new android.hardware.display.WifiDisplayStatus(3, 0, 0, null, new android.hardware.display.WifiDisplay[0], null);'),
    ('override dropped', '    @Override public android.hardware.display.WifiDisplayStatus getWifiDisplayStatus() {',
     '    public android.hardware.display.WifiDisplayStatus getWifiDisplayStatus() {'),
]


def main():
    fails = check(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (3 - len(fails), len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                (td / DMA).parent.mkdir(parents=True)
                s = (ROOT / DMA).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / DMA).write_text(s.replace(a, b))
                f2 = check(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s' % ('KILLED  ' if f2 else 'SURVIVED', name))
        print('mutations: %d survived' % survived)
        fails = fails + ['survivor'] * survived
    print('host_display_wifi_status_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
