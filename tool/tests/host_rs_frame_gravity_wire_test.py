#!/usr/bin/env python3
"""Host test: the wire form of FRAME_GRAVITY in rs_property_wire.cpp (B-4 Phase 1 Part 2, PR-A).

OH 7.0.0.39:
- rs_modifier_ng_type.h: RSModifierType::CLIP_TO_FRAME = 12 (RSFrameClipModifier);
- rs_property_ng_type.in: X(FRAME_GRAVITY) on line 68, so slot 52 by the wire's ordinal rule (line - 16);
- rs_render_property.h: RSPropertyType::GRAVITY = 19 (INVALID = 0, ...);
- rs_node_command.h: UPDATE_MODIFIER_GRAVITY = 0x0104;
- rs_properties_def.h: enum class Gravity : int32_t, RESIZE = 9;
- rs_frame_clip_modifier.cpp: SetFrameGravity uses Setter<RSProperty, Gravity> -- not animatable (no unit byte);
- only BOUNDS / FRAME write the dedup byte.
The test reads the wire source and checks: the four constants, the DescOf entry (modifier, slot, tag, not animatable,
no dedup, update sub type), that MarshalValue writes the upstream Gravity type (the same RSMarshallingHelper overload
as RSRenderProperty<Gravity>: 4 unpadded bytes), and that OhRsSetFrameGravity sends RsProp::FRAME_GRAVITY with the
value as OHOS::Rosen::Gravity.  With --oh-src DIR the expected values are read from an OH 7.0.0.39 tree instead.
--selftest-mutations applies source mutations; each must fail a check.
Run: python3 tool/tests/host_rs_frame_gravity_wire_test.py [--oh-src DIR] [--selftest-mutations]
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WIRE = 'src/framework/app-bridge/core/jni/rs_property_wire.cpp'
EXPECT = {'mod': 12, 'slot': 52, 'tag': 19, 'sub': 0x0104, 'resize': 9, 'animatable': False}


def oh_expect(oh):
    m = Path(oh) / 'foundation/graphic/graphic_2d/rosen/modules'
    base = m / 'render_service_base'
    mt = (base / 'include/modifier_ng/rs_modifier_ng_type.h').read_text()
    mod = int(re.search(r'\bCLIP_TO_FRAME\s*=\s*(\d+)', mt).group(1))
    lines = (base / 'include/modifier_ng/rs_property_ng_type.in').read_text().split('\n')
    slot = [i + 1 for i, l in enumerate(lines) if l.strip() == 'X(FRAME_GRAVITY)'][0] - 16
    rp = (base / 'include/modifier/rs_render_property.h').read_text()
    body = re.search(r'enum class RSPropertyType : uint8_t \{(.*?)\}', rp, re.S).group(1)
    names = [re.sub(r'//.*', '', l).strip().rstrip(',') for l in body.split('\n')]
    names = [n.split('=')[0].strip() for n in names if n]
    tag = names.index('GRAVITY')
    nc = (base / 'include/command/rs_node_command.h').read_text()
    sub = int(re.search(r'UPDATE_MODIFIER_GRAVITY\s*=\s*(0x[0-9A-Fa-f]+)', nc).group(1), 16)
    pd = (base / 'include/property/rs_properties_def.h').read_text()
    gb = re.search(r'enum class Gravity : int32_t \{(.*?)\}', pd, re.S).group(1)
    gn = [re.sub(r'//.*', '', l).strip().rstrip(',').split('=')[0].strip() for l in gb.split('\n')]
    gn = [n for n in gn if n]
    resize = gn.index('RESIZE')
    fc = (m / 'render_service_client/core/modifier_ng/geometry/rs_frame_clip_modifier.cpp').read_text()
    animatable = 'Setter<RSProperty, Gravity>(RSPropertyType::FRAME_GRAVITY' not in fc
    return {'mod': mod, 'slot': slot, 'tag': tag, 'sub': sub, 'resize': resize, 'animatable': animatable}


def check(src, exp):
    fails = []

    def ok(c, what):
        if not c:
            fails.append(what)

    def const(name):
        m = re.search(r'constexpr uint\d+_t %s = (0x[0-9a-fA-F]+|\d+);' % name, src)
        return int(m.group(1), 0) if m else None
    ok(const('MOD_CLIP_TO_FRAME') == exp['mod'], 'MOD_CLIP_TO_FRAME == %d' % exp['mod'])
    ok(const('SLOT_FRAME_GRAVITY') == exp['slot'], 'SLOT_FRAME_GRAVITY == %d' % exp['slot'])
    ok(const('VT_GRAVITY') == exp['tag'], 'VT_GRAVITY == %d' % exp['tag'])
    ok(const('SUB_UPDATE_GRAVITY') == exp['sub'], 'SUB_UPDATE_GRAVITY == 0x%x' % exp['sub'])
    d = re.search(r'case RsProp::FRAME_GRAVITY:\s*return \{ (\w+), (\w+), (\w+), (\w+), (\w+), (\w+) \};', src)
    ok(d is not None, 'DescOf has a FRAME_GRAVITY entry')
    if d:
        ok(d.groups()[:3] == ('MOD_CLIP_TO_FRAME', 'SLOT_FRAME_GRAVITY', 'VT_GRAVITY'), 'DescOf modifier / slot / tag')
        ok(d.group(4) == ('true' if exp['animatable'] else 'false'), 'DescOf animatable == %s' % exp['animatable'])
        ok(d.group(5) == 'false', 'DescOf: no dedup byte')
        ok(d.group(6) == 'SUB_UPDATE_GRAVITY', 'DescOf update sub type')
    ok(re.search(r'OHOS::Rosen::Gravity gravity = ', src) is not None, 'PropValue holds the upstream Gravity type')
    ok(re.search(r'case VT_GRAVITY:\s*return RSMarshallingHelper::Marshalling\(parcel, val\.gravity\);', src) is not None,
       'MarshalValue writes val.gravity through RSMarshallingHelper')
    fn = re.search(r'void OhRsSetFrameGravity\(NodeId nodeId, int32_t gravity\)\s*\{(.*?)\n\}', src, re.S)
    ok(fn is not None and 'static_cast<OHOS::Rosen::Gravity>(gravity)' in fn.group(1)
       and 'SendProperty(nodeId, RsProp::FRAME_GRAVITY, v)' in fn.group(1), 'OhRsSetFrameGravity sends FRAME_GRAVITY')
    ok(exp['resize'] == 9, 'Gravity::RESIZE == 9 (the value the client sends)')
    return fails


N_CHECKS = 13

MUTATIONS = [
    ('slot 51', 'constexpr uint16_t SLOT_FRAME_GRAVITY = 52;', 'constexpr uint16_t SLOT_FRAME_GRAVITY = 51;'),
    ('modifier 13', 'constexpr uint16_t MOD_CLIP_TO_FRAME = 12;', 'constexpr uint16_t MOD_CLIP_TO_FRAME = 13;'),
    ('tag 18', 'constexpr uint8_t VT_GRAVITY = 19;', 'constexpr uint8_t VT_GRAVITY = 18;'),
    ('update INT', 'constexpr uint16_t SUB_UPDATE_GRAVITY = 0x0104;', 'constexpr uint16_t SUB_UPDATE_GRAVITY = 0x0102;'),
    ('animatable', 'VT_GRAVITY, false, false, SUB_UPDATE_GRAVITY', 'VT_GRAVITY, true, false, SUB_UPDATE_GRAVITY'),
    ('dedup byte', 'VT_GRAVITY, false, false, SUB_UPDATE_GRAVITY', 'VT_GRAVITY, false, true, SUB_UPDATE_GRAVITY'),
    ('marshalled as float', 'return RSMarshallingHelper::Marshalling(parcel, val.gravity);',
     'return RSMarshallingHelper::Marshalling(parcel, val.f);'),
    ('setter sends another property', 'SendProperty(nodeId, RsProp::FRAME_GRAVITY, v);', 'SendProperty(nodeId, RsProp::ALPHA, v);'),
]


def main():
    exp = EXPECT
    if '--oh-src' in sys.argv:
        exp = oh_expect(sys.argv[sys.argv.index('--oh-src') + 1])
        print('expectations from OH headers: %s' % exp)
    src = (ROOT / WIRE).read_text()
    fails = check(src, exp)
    for f in fails:
        print('FAIL ' + f)
    print('passed=%d failed=%d' % (N_CHECKS - len(fails), len(fails)))
    rc = 1 if fails else 0
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, a, b in MUTATIONS:
            if src.count(a) != 1:
                print('MUTATION BADPAT %s (%d)' % (name, src.count(a)))
                survived += 1
                continue
            f2 = check(src.replace(a, b), exp)
            survived += 0 if f2 else 1
            print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0]) if f2 else ''))
        print('mutations: %d survived' % survived)
        rc = rc or (1 if survived else 0)
    return rc


if __name__ == '__main__':
    sys.exit(main())
