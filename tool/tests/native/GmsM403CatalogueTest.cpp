// Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0
// Platform boundary fixture; the actual patched production method is inserted at METHOD below.
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <map>
#include <memory>
#include <string>
#include <vector>
#include <shared_mutex>
#include <mutex>
#include <thread>
#include <atomic>
#include <chrono>
#include <functional>
using ErrCode = int32_t;
constexpr int ERR_OK=0, ERR_BUNDLE_MANAGER_SYSTEM_API_DENIED=-1,
    ERR_BUNDLE_MANAGER_PERMISSION_DENIED=-2, ERR_BUNDLE_MANAGER_INTERNAL_ERROR=-3;
namespace Constants { [[maybe_unused]] constexpr int BASE_USER_RANGE=200000; constexpr const char *PERMISSION_GET_INSTALLED_BUNDLE_LIST="permission"; }
enum class BundleType { APP, APP_ANDROID=10 };
enum class GetBundleInfoFlag { GET_BUNDLE_INFO_WITH_APPLICATION=1, GET_BUNDLE_INFO_WITH_SIGNATURE_INFO=0x80, GET_BUNDLE_INFO_WITH_DISABLE=0x40, GET_BUNDLE_INFO_EXCLUDE_CLONE=0x4000,
    GET_BUNDLE_INFO_WITH_MENU=0x100000, GET_BUNDLE_INFO_WITH_CLOUD_KIT=0x200000 };
struct ApplicationInfo { std::string bundleName,codePath,secret; int uid=-1,appIndex=0;
    bool enabled=true; uint64_t accessTokenId=0; BundleType bundleType=BundleType::APP; };
struct BundleInfo { std::string name,secret; int uid=-1,appIndex=0; int64_t installTime=0,updateTime=0;
    uint32_t versionCode=0; ApplicationInfo applicationInfo; struct { std::string fingerprint,other; } signatureInfo; };
static bool m403=false,d2=false,d2Set=false,systemApp=false,permission=false;
static int uid=20010001,pid=10;
namespace OHOS::system { bool GetBoolParameter(const std::string& name,bool fallback) {
    if(name=="persist.oh.adapter.gms_m403")return m403;
    if(name=="persist.oh.adapter.gms_d2")return d2Set ? d2 : fallback;
    return fallback;
} }
[[maybe_unused]] static bool IsGmsD2Enabled() { return d2; }
struct IPCSkeleton { static int GetCallingUid(){return uid;} static int GetCallingPid(){return pid;} };
struct BundlePermissionMgr { static bool IsSystemApp(){return systemApp;}
    static bool VerifyCallingPermissionForAll(const char*){return permission;}
    static void AddPermissionUsedRecord(const char*,int,int){} };
static std::function<void()> readHook,legacyBulkHook;static int snapshotLastFlags;
struct InnerSnapshot {
    BundleInfo value;int materializeRc=0;
    BundleType GetApplicationBundleType() const{return value.applicationInfo.bundleType;}
    bool IsDisabled() const{return false;}
    int GetUid(int user) const{return value.uid/200000==user?value.uid:-1;}
    int GetBundleInfoV9(int flags,BundleInfo& out,int) const{snapshotLastFlags=flags;if(readHook)readHook();if(materializeRc)return materializeRc;if(!value.applicationInfo.enabled&&!(flags&0x40))return -8;out=value;if(!(flags&0x80))out.signatureInfo.fingerprint.clear();return 0;}
};
using InnerBundleInfo=InnerSnapshot;
struct DataMgr {
    mutable std::shared_mutex bundleInfoMutex_;std::map<std::string,InnerBundleInfo> bundleInfos_;
    // SNAPSHOT_API
    void refresh(){std::unique_lock<std::shared_mutex> g(bundleInfoMutex_);bundleInfos_.clear();for(const auto& b:rows)bundleInfos_[b.name]=InnerSnapshot{b,snapshotError?snapshotError:rc};for(const auto& item:installed)bundleInfos_[item.first]=InnerSnapshot{item.second,0};}
 std::map<std::string,BundleInfo> installed; std::vector<BundleInfo> rows;
    int calls=0,rc=0,lastFlags=0;bool omitDisabled=false;int snapshotError=0;
    std::map<std::string,InnerSnapshot> GetAllInnerBundleInfos(){std::shared_lock<std::shared_mutex> g(bundleInfoMutex_);return bundleInfos_;}
    bool GetBundlesForUid(int id,std::vector<std::string>& names){for(const auto& item:installed)if(item.second.uid==id){names.push_back(item.first);break;}return !names.empty();}
    int GetBundleInfoV9(const std::string& name,int flags,BundleInfo& out,int) {
        auto it=installed.find(name);if(it==installed.end())return -5;out=it->second;
        if(!(flags&0x80)){out.signatureInfo.fingerprint.clear();}
        return 0;
    }
    int GetBundleInfosV9(int flags,std::vector<BundleInfo>& out,int) {
        if(legacyBulkHook){legacyBulkHook();}
        ++calls;lastFlags=flags;if(rc)return rc;
        auto all=rows;
        for(const auto& item:installed){bool found=false;for(const auto& row:all)if(row.name==item.first)found=true;if(!found)all.push_back(item.second);}
        for(auto& b:all) {
            // OH7 dataMgr: user-disabled records require WITH_DISABLE; global IsDisabled remains skipped.
            if(!b.applicationInfo.enabled && (!(flags&0x40)||omitDisabled))continue;
            if(b.appIndex>0 && (flags&0x4000))continue;
            out.push_back(b);
        }
        return 0;
    }
};
static std::shared_ptr<DataMgr> data=std::make_shared<DataMgr>();
struct BmsExtensionClient { int GetBundleInfos(int,std::vector<BundleInfo>&,int,bool){return -9;} };
struct BundleMgrHostImpl { std::shared_ptr<DataMgr> GetDataMgrFromService(){if(data)data->refresh();return data;}
    ErrCode GetBundleInfosV9(int32_t,std::vector<BundleInfo>&,int32_t); };
#define LOG_E(...)
#define LOG_D(...)
#define APP_LOGI_NOFUNC(...)
// METHOD
static int assertions=0;
static void check(bool value,const char* why){++assertions;if(!value){std::cerr<<"FAIL "<<why<<'\n';std::exit(1);}}
static BundleInfo record(std::string name,int id=20010001) {
    BundleInfo b;b.name=name;b.uid=id;b.installTime=100;b.updateTime=101;b.versionCode=9;
    b.applicationInfo.bundleName=name;b.applicationInfo.uid=id;b.applicationInfo.codePath="/data/"+name;
    b.applicationInfo.bundleType=BundleType::APP_ANDROID;b.applicationInfo.accessTokenId=999;
    b.secret="hidden";b.applicationInfo.secret="hidden";b.signatureInfo.fingerprint=name=="com.google.android.gms"?"5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402":"7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";b.signatureInfo.other="hidden";return b;
}
static void reset() {
    data=std::make_shared<DataMgr>();uid=20010001;systemApp=false;permission=false;m403=false;d2=false;d2Set=false;
    data->installed["com.google.android.gms"]=record("com.google.android.gms");
    data->rows={record("com.google.android.gms"),record("disabled",20010002)};
    data->rows.back().applicationInfo.enabled=false;
}
int main(){
    BundleMgrHostImpl host;std::vector<BundleInfo> out;
    reset();check(host.GetBundleInfosV9(0x81,out,100)==-1,"default off stock deny");check(data->calls==0,"off no enumeration");
    // The preprocessor-OFF binary executes only these stock-equivalence controls.
#ifndef OH_ADAPTER_ANDROID
    m403=true;d2=true;check(host.GetBundleInfosV9(0x81,out,100)==-1,"compiled off stock deny");
#else
    m403=true;check(host.GetBundleInfosV9(0x81,out,100)==-1,"legacy gms_m403 alone denied when gms_d2 is off");check(data->calls==0,"legacy m403 no enumeration");
    m403=false;d2=true;d2Set=true;check(host.GetBundleInfosV9(0x81,out,100)==0,"d2 on admits installed core");
    check(snapshotLastFlags==0x40c1,"internal flags exact");check(out.size()==2,"disabled package retained");
    check(!out[1].applicationInfo.enabled,"disabled status preserved");
    check(out[0].applicationInfo.accessTokenId==0,"batch token redacted");
    check(out[0].secret.empty()&&out[0].applicationInfo.secret.empty()&&out[0].signatureInfo.other.empty(),"minimal fields");
    check(out[0].signatureInfo.fingerprint=="5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402"&&out[0].installTime==100&&out[0].updateTime==101,"allowed fields retained");
    out.clear();d2=true;d2Set=true;m403=false;check(host.GetBundleInfosV9(1,out,100)==0,"d2 gate independently admits");
    check(out[0].signatureInfo.fingerprint.empty(),"signature omitted without flag");
    for(int flags:{0,0x40,0x4000,0x41,0x4081,0x91,-1})check(host.GetBundleInfosV9(flags,out,100)==-1,"external flags rejected");
    check(host.GetBundleInfosV9(1,out,101)==-2,"cross user denied");uid=-1;check(host.GetBundleInfosV9(1,out,100)==-2,"invalid uid denied");
    reset();d2=true;uid=20010002;check(host.GetBundleInfosV9(1,out,100)==-1,"ordinary APK denied");
    for(const auto& bad:{std::string(),std::string("forged"),std::string(64,'A'),std::string(64,'0'),std::string("7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053")}) {
        reset();d2=true;data->installed.begin()->second.signatureInfo.fingerprint=bad;
        check(host.GetBundleInfosV9(0x81,out,100)==-1,"empty malformed forged or historical signer denied");
    }
    reset();d2=true;data->installed["ordinary"]=record("ordinary");
    check(host.GetBundleInfosV9(0x81,out,100)==-1,"unknown same-UID member cannot borrow a core signer");
    reset();d2=true;data->installed["com.google.android.gsf"]=record("com.google.android.gsf");
    check(host.GetBundleInfosV9(0x81,out,100)==0,"verified GSF/GMS protected shared UID accepted");
    data->installed["com.google.android.gsf"].signatureInfo.fingerprint.clear();
    check(host.GetBundleInfosV9(0x81,out,100)==-1,"empty shared member signature denies whole group");
    reset();d2=true;data->installed["com.android.vending"]=record("com.android.vending");
    check(host.GetBundleInfosV9(0x81,out,100)==-1,"Vending must retain an independent UID");
    reset();d2=true;data->omitDisabled=true;out.clear();
    check(host.GetBundleInfosV9(0x81,out,100)==0&&out.size()==2,"locked snapshot bypasses lossy legacy bulk materialization");
    reset();d2=true;data->snapshotError=-99;out.clear();
    check(host.GetBundleInfosV9(0x81,out,100)==-99&&out.empty(),"inventory materialization failure not absence");
    reset();d2=true;data->installed.begin()->second.applicationInfo.enabled=false;
    check(host.GetBundleInfosV9(1,out,100)==-1,"disabled caller denied");
    reset();d2=true;data->installed.begin()->second.applicationInfo.codePath.clear();
    check(host.GetBundleInfosV9(1,out,100)==-1,"uncommitted caller denied");
    reset();d2=true;data->installed.begin()->second.applicationInfo.bundleType=BundleType::APP;
    check(host.GetBundleInfosV9(1,out,100)==-1,"HAP caller denied");
    // R1_RACE_BEGIN
    reset();d2=true;
    std::atomic<bool> requested{false},attempted{false},committed{false};int reads=0;
    auto pauseForCommit=[&](){requested.store(true);while(!attempted.load())std::this_thread::yield();for(int n=0;n<100&&!committed.load();++n)std::this_thread::sleep_for(std::chrono::milliseconds(1));};
    readHook=[&](){if(++reads==4)pauseForCommit();};legacyBulkHook=pauseForCommit;
    auto raced=data;
    std::thread writer([&](){while(!requested.load())std::this_thread::yield();attempted.store(true);std::unique_lock<std::shared_mutex> lock(raced->bundleInfoMutex_);auto bad=record("zz.untrusted");bad.signatureInfo.fingerprint.clear();raced->installed[bad.name]=bad;raced->rows.push_back(bad);raced->bundleInfos_[bad.name]=InnerSnapshot{bad,0};committed.store(true);});
    out.clear();auto during=host.GetBundleInfosV9(0x81,out,100);readHook={};legacyBulkHook={};writer.join();
    bool exposed=false;for(const auto& item:out)exposed=exposed||item.name=="zz.untrusted";
    check(during!=ERR_OK||!exposed,"same-UID commit between admission and bulk cannot enter a verified catalogue");
    out.clear();check(host.GetBundleInfosV9(0x81,out,100)==-1,"next generation redoes signature admission after committed member");
    // R1_RACE_END
    reset();d2=true;auto clone=record("clone",20010003);clone.appIndex=1;clone.applicationInfo.appIndex=1;
    auto hiddenClone=record("badClone",20010004);hiddenClone.applicationInfo.appIndex=1;
    auto hap=record("oh.hap");hap.applicationInfo.bundleType=BundleType::APP;
    data->rows.push_back(clone);data->rows.push_back(hiddenClone);data->rows.push_back(hap);data->rows.push_back(record("otherUser",20210001));
    out.clear();check(host.GetBundleInfosV9(1,out,100)==0&&out.size()==2,"clone HAP other-user excluded");
    auto saved=out;data->rc=-87;check(host.GetBundleInfosV9(1,out,100)==-87,"backend error preserved");
    check(out.size()==saved.size(),"no partial output on backend error");
    data=nullptr;check(host.GetBundleInfosV9(1,out,100)==-3,"backend absent error");
#endif
    reset();systemApp=true;permission=true;
#ifdef OH_ADAPTER_ANDROID
    d2=true;uid=1000;out.clear();check(host.GetBundleInfosV9(1,out,100)==0,"ON native system caller retains stock permission route");
    reset();d2=true;systemApp=true;permission=true;uid=20010002;data->installed["ordinary"]=record("ordinary",uid);
    check(host.GetBundleInfosV9(1,out,100)==-1,"ON ordinary Android caller has no bulk privilege even if system bit is set");
    reset();systemApp=true;permission=true;
#endif
    check(host.GetBundleInfosV9(1,out,100)==0,"off stock system path");
    std::cout<<"GMS_M403_CATALOGUE_PASS assertions="<<assertions<<'\n';
}
