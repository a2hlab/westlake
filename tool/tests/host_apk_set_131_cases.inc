// the 38 #131 round-2 cases (hosttest-131-r2), unchanged: switch off, no facts entry (host_apk_set_test.py)
int main() {
    // ---- #131 round-2 cases (38) ----
    expect("R2-1 pure-Java base + config.armeabi_v7a on arm64 -> refused", {base(), split("config.armeabi_v7a", {"armeabi-v7a"})}, false);
    expect("R2-1 base v7-only alone on arm64 -> refused", {base({"armeabi-v7a"})}, false);
    expect("R2-1 pure-Java base + config.arm64_v8a -> arm64", {base(), split("config.arm64_v8a", {"arm64-v8a"})}, true, "arm64-v8a");
    expect("R2-1 base arm64 + config.armeabi_v7a -> arm64 (split contributes none)", {base({"arm64-v8a"}), split("config.armeabi_v7a", {"armeabi-v7a"})}, true, "arm64-v8a");
    expect("R2-1 base v7-only + config.arm64_v8a -> arm64 (AOSP accepts)", {base({"armeabi-v7a"}), split("config.arm64_v8a", {"arm64-v8a"})}, true, "arm64-v8a");
    expect("R2-1 no native code anywhere -> accepted, no ABI", {base(), split("config.xxhdpi")}, true, "");
    expect("R2-1 single pure-Java base", {base()}, true, "");
    expect("R2-1 single base arm64", {base({"arm64-v8a", "x86_64"})}, true, "arm64-v8a");
    expect("R2-6 config.armeabi listed before config.armeabi_v7a -> armeabi-v7a",
           {base(json::array(), ARM32), split("config.armeabi", {"armeabi"}, ARM32), split("config.armeabi_v7a", {"armeabi-v7a"}, ARM32)}, true, "armeabi-v7a");
    expect("R2-6 only config.armeabi on a v7 device -> armeabi", {base(json::array(), ARM32), split("config.armeabi", {"armeabi"}, ARM32)}, true, "armeabi");
    expect("old JSON base primaryAbi arm64", {json{{"bundleName", "p.a"}, {"versionCode", 7}, {"primaryAbi", "arm64-v8a"}}}, true, "arm64-v8a");
    expect("old JSON base no native code", {json{{"bundleName", "p.a"}, {"versionCode", 7}}}, true, "");
    expect("F1 one split alone -> refused", {split("config.arm64_v8a", {"arm64-v8a"})}, false);
    expect("F2 isolatedSplits base + split -> refused", {base(json::array(), ARM64, true), split("config.xxhdpi")}, false);
    expect("F2 isolatedSplits base alone -> accepted", {base(json::array(), ARM64, true)}, true, "");
    expect("F8 versionCodeMajor mismatch -> refused", {base(json::array(), ARM64, false, 7, 1), split("config.xxhdpi", json::array(), ARM64, 7, 0)}, false);
    expect("two bases -> refused", {base(), base()}, false);
    expect("duplicate split -> refused", {base(), split("config.xxhdpi"), split("config.xxhdpi")}, false);
    for (const char *good : {"config.arm64_v8a", "config.xxhdpi", "a", "Ab.c9_d", "a..b", ".a", "a.", "feature_one"})
        expect(std::string("R2-5 split name '") + good + "' accepted (AOSP accepts)", {base(), split(good)}, true, "");
    for (const char *bad : {"1abc", "_a", "a-b", "a b", "config.1x", "a._b", "a/b"})
        expect(std::string("R2-5 split name '") + bad + "' refused (AOSP refuses)", {base(), split(bad)}, false);
    expect("split name of 200 chars accepted", {base(), split(std::string(200, 'a').c_str())}, true, "");
    expect("split name of 201 chars refused (file-name cap)", {base(), split(std::string(201, 'a').c_str())}, false);
    expect("nativeAbis not an array -> refused", {json{{"bundleName", "p.a"}, {"splitName", ""}, {"nativeAbis", "arm64-v8a"}}}, false);
    expect("nativeAbis holding a non-string -> refused", {json{{"bundleName", "p.a"}, {"splitName", ""}, {"nativeAbis", {1}}}}, false);
    expect("supportedAbis holding a non-string -> refused", {json{{"bundleName", "p.a"}, {"splitName", ""}, {"supportedAbis", {true}}}}, false);
