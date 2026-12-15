#!/usr/bin/env python3
# host-suite: darwin-safe
"""Compile the actual applied OH7 GetBundleInfosV9 patch with explicit platform boundary fixtures.
No IPC, device token admission, libbms ABI or Android process is qualified by this host test.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors
except ImportError:
    mutanchors = None
import hostreq
ROOT=Path(__file__).resolve().parents[2]
PATCH='src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-m403-catalogue.cpp.patch'
TARGET='foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.cpp'
FIXTURE='tool/tests/fixtures/oh7_GetBundleInfosV9.cpp'
DRIVER='tool/tests/native/GmsM403CatalogueTest.cpp'
HEADER_PATCH='src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_mgr.gms-m403-snapshot.h.patch'
HEADER_TARGET='foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_mgr.h'
HEADER_FIXTURE='tool/tests/fixtures/oh7_bundle_data_mgr_catalogue_header.h'
MUTANTS=[
 ('H1_snapshot_lock','std::shared_lock<std::shared_mutex>(bundleInfoMutex_), bundleInfos_','std::shared_lock<std::shared_mutex>(bundleInfoMutex_, std::defer_lock), bundleInfos_'),
 ('B22_all_uid_members','members.emplace_back(member.name);','if (members.empty()) members.emplace_back(member.name);'),
 ('B17_probe_signature', '| static_cast<int32_t>(GetBundleInfoFlag::GET_BUNDLE_INFO_WITH_SIGNATURE_INFO)', '| static_cast<int32_t>(GetBundleInfoFlag::GET_BUNDLE_INFO_WITH_APPLICATION)'),
 ('B18_pinned_signer', 'return !expected.empty() && fingerprint == expected;', 'return expected.empty() || fingerprint != expected;'),
 ('B19_shared_member', '!verifiedSigner(name, member.signatureInfo.fingerprint)', 'false'),
 ('B20_vending_uid', 'if (hasVending && androidMembers != 1)', 'if (hasVending && androidMembers == 0)'),
 ('B21_complete_inventory', 'if (materialized != ERR_OK)', 'if (false)'),
 ('B01_m403_gate','if (IsGmsD2Enabled()) {','if (OHOS::system::GetBoolParameter("persist.oh.adapter.gms_m403", false) || IsGmsD2Enabled()) {'),
 ('B02_d2_gate','IsGmsD2Enabled()','true'),
 ('B22_legacy_d2','if (IsGmsD2Enabled()) {','if (IsGmsD2Enabled() || OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", true)) {'),
 ('B03_cross_user','userId != callingUid / Constants::BASE_USER_RANGE','false'),
 ('B04_flags','flags != 0x01 && flags != 0x81','false'),
 ('B05_disabled_inclusion','const int32_t internalFlags = flags\n+                | static_cast<int32_t>(GetBundleInfoFlag::GET_BUNDLE_INFO_WITH_DISABLE)','const int32_t internalFlags = flags\n+                | static_cast<int32_t>(GetBundleInfoFlag::GET_BUNDLE_INFO_WITH_APPLICATION)'),
 ('B06_clone_flag','| static_cast<int32_t>(GetBundleInfoFlag::GET_BUNDLE_INFO_EXCLUDE_CLONE);\n+            std::vector<BundleInfo> raw;','| static_cast<int32_t>(GetBundleInfoFlag::GET_BUNDLE_INFO_WITH_APPLICATION);\n+            std::vector<BundleInfo> raw;'),
 ('B07_caller_uid','caller.uid == callingUid','caller.uid != callingUid'),
 ('B08_caller_enabled','caller.applicationInfo.enabled &&','true &&'),
 ('B09_committed','!caller.applicationInfo.codePath.empty()','true'),
 ('B10_android_only','record.applicationInfo.bundleType != BundleType::APP_ANDROID','false'),
 ('B11_output_user','record.uid / Constants::BASE_USER_RANGE != userId','false'),
 ('B12_output_clone','record.applicationInfo.appIndex != 0','false'),
 ('B13_token','minimal.applicationInfo.accessTokenId = 0;','minimal.applicationInfo.accessTokenId = record.applicationInfo.accessTokenId;'),
 ('B14_disabled_status','minimal.applicationInfo.enabled = record.applicationInfo.enabled;','minimal.applicationInfo.enabled = true;'),
 ('B15_error','return result;','return ERR_OK;'),
 ('B16_signature','if ((flags & 0x80) != 0)','if (true)'),
]

def apply_mutation(name,text,old,new):
 if text.count(old)!=1:raise ValueError('BADPAT '+name)
 changed=text.replace(old,new,1)
 if name=='B09_committed':
  # Both caller and same-UID member gates enforce committed codePath; remove the whole policy.
  extra='member.updateTime < member.installTime || member.applicationInfo.codePath.empty() ||'
  if changed.count(extra)!=1:raise ValueError('BADPAT B09 member gate')
  changed=changed.replace(extra,'member.updateTime < member.installTime || false ||',1)
 if name=='B10_android_only':
  extra='inner.GetApplicationBundleType() != BundleType::APP_ANDROID || inner.IsDisabled() || inner.GetUid(user) < 0'
  if changed.count(extra)!=1:raise ValueError('B10 collection policy anchor')
  changed=changed.replace(extra,'false || inner.IsDisabled() || inner.GetUid(user) < 0',1)
 if name=='B11_output_user':
  extra='inner.IsDisabled() || inner.GetUid(user) < 0'
  if changed.count(extra)!=1:raise ValueError('B11 collection user anchor')
  changed=changed.replace(extra,'inner.IsDisabled() || false',1)
 if name=='B06_clone_flag':
  for extra in ['record.uid / Constants::BASE_USER_RANGE != userId || record.appIndex != 0','record.applicationInfo.appIndex != 0)']:
   if changed.count(extra)!=1:raise ValueError('B06 clone policy anchor')
  changed=changed.replace('record.uid / Constants::BASE_USER_RANGE != userId || record.appIndex != 0','record.uid / Constants::BASE_USER_RANGE != userId || false',1).replace('record.applicationInfo.appIndex != 0)','false)',1)
 if name=='B16_signature':
  extra='readAll(internalFlags, raw, userId)'
  if changed.count(extra)!=1:raise ValueError('B16 read-side signature minimization anchor')
  changed=changed.replace(extra,'readAll(internalFlags | 0x80, raw, userId)',1)
 return changed

def save(p,obj):p.write_text(json.dumps(obj,indent=2)+'\n')
def command(out,name,argv,cwd=None):
 save(out/(name+'.argv.json'),[str(x) for x in argv])
 try:q=subprocess.run(argv,cwd=cwd,capture_output=True,timeout=45)
 except subprocess.TimeoutExpired as e:
  (out/(name+'.stdout')).write_bytes(e.stdout or b'');(out/(name+'.stderr')).write_bytes(e.stderr or b'')
  (out/(name+'.rc')).write_text('TIMEOUT\n');raise
 (out/(name+'.stdout')).write_bytes(q.stdout);(out/(name+'.stderr')).write_bytes(q.stderr)
 (out/(name+'.rc')).write_text(str(q.returncode)+'\n');return q

def classify_run(rc,stdout,stderr,baseline=False):
 ok=rc==0 and b'GMS_M403_CATALOGUE_PASS' in stdout
 if baseline:return 'PASS' if ok else 'FAIL'
 if rc==1 and stderr.startswith(b'FAIL '):return 'KILLED'
 return 'SURVIVED' if ok else 'ERROR'

def check_classification():
 cases=[(1,b'',b'FAIL actual assertion\n','KILLED'),(127,b'',b'command missing','ERROR'),
        (-15,b'',b'','ERROR'),(1,b'',b'uncaught exception','ERROR'),(0,b'',b'','ERROR'),
        (0,b'GMS_M403_CATALOGUE_PASS',b'','SURVIVED')]
 for rc,out,err,expected in cases:
  if classify_run(rc,out,err)!=expected:raise AssertionError('catalogue execution failure counted as mutation kill')
 return [dict(rc=rc,stdout=out.decode(),stderr=err.decode(),verdict=expected) for rc,out,err,expected in cases]

def main():
 text=(ROOT/PATCH).read_text()
 if mutanchors.only():
  for name,old,new in MUTANTS:mutanchors.call(name,lambda t,n=name,o=old,r=new:apply_mutation(n,t,o,r),(ROOT/HEADER_PATCH).read_text() if name.startswith('H') else text)
  mutanchors.done(len(MUTANTS))
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path);p.add_argument('--source-root',type=Path,default=ROOT);p.add_argument('--selftest-mutations',action='store_true');p.add_argument('--case',choices=['snapshot-race']);args=p.parse_args()
 if args.out is None:
  base=Path.home()/'.cache/westlake-host-tests'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-m403-catalogue');base.mkdir(parents=True,exist_ok=True)
  args.out=Path(tempfile.mkdtemp(dir=base))/'receipt'
 text=(args.source_root/PATCH).read_text()
 args.out.mkdir(parents=True,exist_ok=False)
 save(args.out/'CLASSIFIER-CONTROLS.json',check_classification())
 compiler=shutil.which('c++')
 if compiler is None:hostreq.skip('host_gms_m403_catalogue_test.py','C++ compiler required')
 save(args.out/'SOURCE-SHA256.json',{n:hashlib.sha256(((args.source_root if n==PATCH else ROOT)/n).read_bytes()).hexdigest() for n in [PATCH,FIXTURE,DRIVER,HEADER_PATCH,HEADER_FIXTURE]})
 version=command(args.out,'compiler',[compiler,'--version']);assert version.returncode==0
 fixture=(ROOT/FIXTURE).read_text();driver=(ROOT/DRIVER).read_text();results=[];bad=False
 if args.case=='snapshot-race':
  begin=driver.index('    // R1_RACE_BEGIN');end=driver.index('    // R1_RACE_END',begin)
  driver=driver[:driver.index('int main(){')]+'int main(){BundleMgrHostImpl host;std::vector<BundleInfo> out;\n'+driver[begin:end]+'std::cout<<"GMS_M403_CATALOGUE_PASS race\\n";return 0;}\n'
 jobs=[('baseline',None,None)]+(MUTANTS if args.selftest_mutations else [])
 for name,old,new in jobs:
  folder=args.out/name;folder.mkdir();source=folder/TARGET;source.parent.mkdir(parents=True)
  source.write_text('\n'*676+fixture)
  patch=text
  if old is not None:
   if not name.startswith('H'):patch=apply_mutation(name,text,old,new)
  patchfile=folder/'change.patch';patchfile.write_text(patch)
  q=command(folder,'apply',['/usr/bin/patch','--batch','-p1','-i',str(patchfile.resolve())],folder)
  if q.returncode:raise RuntimeError('patch application failed '+name)
  # Compile the complete real method, not a second implementation of its policy.
  body=source.read_text().lstrip('\n');header=folder/HEADER_TARGET;header.parent.mkdir(parents=True,exist_ok=True);header.write_text('\n'*995+(ROOT/HEADER_FIXTURE).read_text());hp=folder/'header.patch';hp.write_text(apply_mutation(name,(ROOT/HEADER_PATCH).read_text(),old,new) if name.startswith('H') else (ROOT/HEADER_PATCH).read_text())
  q=command(folder,'apply-header',['/usr/bin/patch','--batch','-p1','-i',str(hp.resolve())],folder)
  if q.returncode:raise RuntimeError('header patch application failed')
  applied=header.read_text();start=applied.index('#ifdef OH_ADAPTER_ANDROID');end=applied.index('#endif',start)+len('#endif');api=applied[start:end]
  unit=folder/'driver.cpp';unit.write_text(driver.replace('// METHOD',body).replace('// SNAPSHOT_API',api))
  q=command(folder,'compile',[compiler,'-std=c++17','-Wall','-Wextra','-Werror','-DOH_ADAPTER_ANDROID',str(unit),'-o',str(folder/'driver')])
  if q.returncode:verdict='NOCOMPILE'
  else:
   q=command(folder,'run',[str(folder/'driver')])
   verdict=classify_run(q.returncode,q.stdout,q.stderr,baseline=old is None)
  results.append(dict(case=name,verdict=verdict));save(args.out/'RESULT.json',dict(cases=results,scope=__doc__))
  if verdict not in ('PASS','KILLED'):
   if old is None:return 1
   bad=True
  if old is None and args.case is None:
   q=command(folder,'compile-off',[compiler,'-std=c++17','-Wall','-Wextra','-Werror',str(unit),'-o',str(folder/'driver-off')])
   if q.returncode:return 1
   q=command(folder,'run-off',[str(folder/'driver-off')])
   if q.returncode or b'GMS_M403_CATALOGUE_PASS' not in q.stdout:return 1
 print('GMS_M403_CATALOGUE_HOST_'+('FAIL' if bad else 'PASS')+' cases='+str(len(results)));return 1 if bad else 0
if __name__=='__main__':sys.exit(main())
