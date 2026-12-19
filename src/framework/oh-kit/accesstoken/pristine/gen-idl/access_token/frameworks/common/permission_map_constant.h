
/*
 * Copyright (c) 2025 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#ifndef PERMISSION_DEFINITION_PARSER_H
#define PERMISSION_DEFINITION_PARSER_H

#include "permission_map.h"

namespace OHOS {
namespace Security {
namespace AccessToken {
const static char PERMISSION_NAME_0[] = "ohos.permission.CRYPTO_EXTENSION_REGISTER";
const static char PERMISSION_NAME_1[] = "ohos.permission.CONNECT_CRYPTO_EXTENSION";
const static char PERMISSION_NAME_2[] = "ohos.permission.ACCESS_BIOMETRIC";
const static char PERMISSION_NAME_3[] = "ohos.permission.ACCESS_BBOX_DIR";
const static char PERMISSION_NAME_4[] = "ohos.permission.SUBSCRIBE_SWING_ABILITY";
const static char PERMISSION_NAME_5[] = "ohos.permission.MANAGER_SWING_MOTION";
const static char PERMISSION_NAME_6[] = "ohos.permission.GET_ALL_APP_ACCOUNTS";
const static char PERMISSION_NAME_7[] = "ohos.permission.MANAGE_SECURE_SETTINGS";
const static char PERMISSION_NAME_8[] = "ohos.permission.NFC_TAG";
const static char PERMISSION_NAME_9[] = "ohos.permission.GET_RUNNING_INFO";
const static char PERMISSION_NAME_10[] = "ohos.permission.CLEAN_APPLICATION_DATA";
const static char PERMISSION_NAME_11[] = "ohos.permission.RUNNING_STATE_OBSERVER";
const static char PERMISSION_NAME_12[] = "ohos.permission.CAPTURE_SCREEN";
const static char PERMISSION_NAME_13[] = "ohos.permission.START_ABILIIES_FROM_BACKGROUND";
const static char PERMISSION_NAME_14[] = "ohos.permission.BUNDLE_ACTIVE_INFO";
const static char PERMISSION_NAME_15[] = "ohos.permission.sec.ACCESS_UDID";
const static char PERMISSION_NAME_16[] = "ohos.permission.LAUNCH_DATA_PRIVACY_CENTER";
const static char PERMISSION_NAME_17[] = "ohos.permission.PUBLISH_AGENT_REMINDER";
const static char PERMISSION_NAME_18[] = "ohos.permission.CONTROL_TASK_SYNC_ANIMATOR";
const static char PERMISSION_NAME_19[] = "ohos.permission.INPUT_MONITORING";
const static char PERMISSION_NAME_20[] = "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS_EXTENSION";
const static char PERMISSION_NAME_21[] = "ohos.permission.LISTEN_BUNDLE_CHANGE";
const static char PERMISSION_NAME_22[] = "ohos.permission.GET_BUNDLE_INFO";
const static char PERMISSION_NAME_23[] = "ohos.permission.ACCELEROMETER";
const static char PERMISSION_NAME_24[] = "ohos.permission.GYROSCOPE";
const static char PERMISSION_NAME_25[] = "ohos.permission.GET_BUNDLE_INFO_PRIVILEGED";
const static char PERMISSION_NAME_26[] = "ohos.permission.INSTALL_ALLOW_DOWNGRADE";
const static char PERMISSION_NAME_27[] = "ohos.permission.INSTALL_BUNDLE";
const static char PERMISSION_NAME_28[] = "ohos.permission.ALLOW_USE_BM";
const static char PERMISSION_NAME_29[] = "ohos.permission.cli.INSTALL_BUNDLE";
const static char PERMISSION_NAME_30[] = "ohos.permission.cli.UNINSTALL_BUNDLE";
const static char PERMISSION_NAME_31[] = "ohos.permission.cli.GET_BUNDLE_INFO_PRIVILEGED";
const static char PERMISSION_NAME_32[] = "ohos.permission.cli.REMOVE_BUNDLE_DATA_AND_CACHE_FILES";
const static char PERMISSION_NAME_33[] = "ohos.permission.cli.MANAGE_DISPOSED_APP_STATUS";
const static char PERMISSION_NAME_34[] = "ohos.permission.MANAGE_CLONE_BUNDLE_PREFERENCES";
const static char PERMISSION_NAME_35[] = "ohos.permission.MANAGE_SHORTCUTS";
const static char PERMISSION_NAME_36[] = "ohos.permission.radio.ACCESS_FM_AM";
const static char PERMISSION_NAME_37[] = "ohos.permission.MANAGE_BLUETOOTH";
const static char PERMISSION_NAME_38[] = "ohos.permission.MANAGE_RECENT_SNAPSHOT";
const static char PERMISSION_NAME_39[] = "ohos.permission.SET_WINDOW_ALPHA";
const static char PERMISSION_NAME_40[] = "ohos.permission.ACCESS_NOTIFICATION_POLICY";
const static char PERMISSION_NAME_41[] = "ohos.permission.REQUIRE_FORM";
const static char PERMISSION_NAME_42[] = "ohos.permission.START_DESKTOP_UI_COMPONENT";
const static char PERMISSION_NAME_43[] = "ohos.permission.REMOVE_CACHE_FILES";
const static char PERMISSION_NAME_44[] = "ohos.permission.REBOOT";
const static char PERMISSION_NAME_45[] = "ohos.permission.RUNNING_LOCK";
const static char PERMISSION_NAME_46[] = "ohos.permission.SET_TIME";
const static char PERMISSION_NAME_47[] = "ohos.permission.SET_TIME_ZONE";
const static char PERMISSION_NAME_48[] = "ohos.permission.DOWNLOAD_SESSION_MANAGER";
const static char PERMISSION_NAME_49[] = "ohos.permission.COMMONEVENT_STICKY";
const static char PERMISSION_NAME_50[] = "ohos.permission.SYSTEM_FLOAT_WINDOW";
const static char PERMISSION_NAME_51[] = "ohos.permission.POWER_MANAGER";
const static char PERMISSION_NAME_52[] = "ohos.permission.cli.POWER_MANAGER";
const static char PERMISSION_NAME_53[] = "ohos.permission.REFRESH_USER_ACTION";
const static char PERMISSION_NAME_54[] = "ohos.permission.POWER_OPTIMIZATION";
const static char PERMISSION_NAME_55[] = "ohos.permission.cli.POWER_OPTIMIZATION";
const static char PERMISSION_NAME_56[] = "ohos.permission.cli.BATTERY_INFO";
const static char PERMISSION_NAME_57[] = "ohos.permission.cli.BRIGHTNESS_MANAGER";
const static char PERMISSION_NAME_58[] = "ohos.permission.REBOOT_RECOVERY";
const static char PERMISSION_NAME_59[] = "ohos.permission.MANAGE_LOCAL_ACCOUNTS";
const static char PERMISSION_NAME_60[] = "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS";
const static char PERMISSION_NAME_61[] = "ohos.permission.VIBRATE";
const static char PERMISSION_NAME_62[] = "ohos.permission.CONNECT_IME_ABILITY";
const static char PERMISSION_NAME_63[] = "ohos.permission.CONNECT_SCREEN_SAVER_ABILITY";
const static char PERMISSION_NAME_64[] = "ohos.permission.READ_SCREEN_SAVER";
const static char PERMISSION_NAME_65[] = "ohos.permission.WRITE_SCREEN_SAVER";
const static char PERMISSION_NAME_66[] = "ohos.permission.SET_WALLPAPER";
const static char PERMISSION_NAME_67[] = "ohos.permission.GET_WALLPAPER";
const static char PERMISSION_NAME_68[] = "ohos.permission.CHANGE_ABILITY_ENABLED_STATE";
const static char PERMISSION_NAME_69[] = "ohos.permission.ACCESS_MISSIONS";
const static char PERMISSION_NAME_70[] = "ohos.permission.CLEAN_BACKGROUND_PROCESSES";
const static char PERMISSION_NAME_71[] = "ohos.permission.UPDATE_CONFIGURATION";
const static char PERMISSION_NAME_72[] = "ohos.permission.GET_WIFI_INFO_INTERNAL";
const static char PERMISSION_NAME_73[] = "ohos.permission.USE_BLUETOOTH";
const static char PERMISSION_NAME_74[] = "ohos.permission.DISCOVER_BLUETOOTH";
const static char PERMISSION_NAME_75[] = "ohos.permission.MODIFY_AUDIO_SETTINGS";
const static char PERMISSION_NAME_76[] = "ohos.permission.GET_TELEPHONY_STATE";
const static char PERMISSION_NAME_77[] = "ohos.permission.GET_NETWORK_INFO";
const static char PERMISSION_NAME_78[] = "ohos.permission.PLACE_CALL";
const static char PERMISSION_NAME_79[] = "ohos.permission.SET_NETWORK_INFO";
const static char PERMISSION_NAME_80[] = "ohos.permission.KEEP_BACKGROUND_RUNNING";
const static char PERMISSION_NAME_81[] = "ohos.permission.UPDATE_SYSTEM";
const static char PERMISSION_NAME_82[] = "ohos.permission.FACTORY_RESET";
const static char PERMISSION_NAME_83[] = "ohos.permission.FORCE_FACTORY_RESET";
const static char PERMISSION_NAME_84[] = "ohos.permission.ASSIST_DEVICE_UPDATE";
const static char PERMISSION_NAME_85[] = "ohos.permission.PLUGIN_UPDATE";
const static char PERMISSION_NAME_86[] = "ohos.permission.RECEIVE_UPDATE_MESSAGE";
const static char PERMISSION_NAME_87[] = "ohos.permission.GRANT_SENSITIVE_PERMISSIONS";
const static char PERMISSION_NAME_88[] = "ohos.permission.REVOKE_SENSITIVE_PERMISSIONS";
const static char PERMISSION_NAME_89[] = "ohos.permission.GET_SENSITIVE_PERMISSIONS";
const static char PERMISSION_NAME_90[] = "ohos.permission.SET_TELEPHONY_STATE";
const static char PERMISSION_NAME_91[] = "ohos.permission.NOTIFICATION_CONTROLLER";
const static char PERMISSION_NAME_92[] = "ohos.permission.CONNECTIVITY_INTERNAL";
const static char PERMISSION_NAME_93[] = "ohos.permission.USE_USER_IDM";
const static char PERMISSION_NAME_94[] = "ohos.permission.MANAGE_USER_IDM";
const static char PERMISSION_NAME_95[] = "ohos.permission.ACCESS_USER_AUTH_INTERNAL";
const static char PERMISSION_NAME_96[] = "ohos.permission.ACCESS_PIN_AUTH";
const static char PERMISSION_NAME_97[] = "ohos.permission.GET_WIFI_INFO";
const static char PERMISSION_NAME_98[] = "ohos.permission.SET_WIFI_INFO";
const static char PERMISSION_NAME_99[] = "ohos.permission.GET_WIFI_PEERS_MAC";
const static char PERMISSION_NAME_100[] = "ohos.permission.GET_WIFI_LOCAL_MAC";
const static char PERMISSION_NAME_101[] = "ohos.permission.GET_WIFI_CONFIG";
const static char PERMISSION_NAME_102[] = "ohos.permission.SET_WIFI_CONFIG";
const static char PERMISSION_NAME_103[] = "ohos.permission.MANAGE_ENTERPRISE_WIFI_CONNECTION";
const static char PERMISSION_NAME_104[] = "ohos.permission.MANAGE_WIFI_CONNECTION";
const static char PERMISSION_NAME_105[] = "ohos.permission.MANAGE_WIFI_HOTSPOT";
const static char PERMISSION_NAME_106[] = "ohos.permission.READ_DFX_SYSEVENT";
const static char PERMISSION_NAME_107[] = "ohos.permission.READ_DFX_XPOWER";
const static char PERMISSION_NAME_108[] = "ohos.permission.NFC_CARD_EMULATION";
const static char PERMISSION_NAME_109[] = "ohos.permission.NFC_NOTIFICATION";
const static char PERMISSION_NAME_110[] = "ohos.permission.PERMISSION_USED_STATS";
const static char PERMISSION_NAME_111[] = "ohos.permission.PERMISSION_RECORD_TOGGLE";
const static char PERMISSION_NAME_112[] = "ohos.permission.NOTIFICATION_AGENT_CONTROLLER";
const static char PERMISSION_NAME_113[] = "ohos.permission.MOUNT_UNMOUNT_MANAGER";
const static char PERMISSION_NAME_114[] = "ohos.permission.MOUNT_FORMAT_MANAGER";
const static char PERMISSION_NAME_115[] = "ohos.permission.STORAGE_MANAGER";
const static char PERMISSION_NAME_116[] = "ohos.permission.cli.GET_STORAGE_MANAGER";
const static char PERMISSION_NAME_117[] = "ohos.permission.BACKUP";
const static char PERMISSION_NAME_118[] = "ohos.permission.FILE_ACCESS_MANAGER";
const static char PERMISSION_NAME_119[] = "ohos.permission.GET_DEFAULT_APPLICATION";
const static char PERMISSION_NAME_120[] = "ohos.permission.SET_DEFAULT_APPLICATION";
const static char PERMISSION_NAME_121[] = "ohos.permission.ACCESS_IDS";
const static char PERMISSION_NAME_122[] = "ohos.permission.MANAGE_DISPOSED_APP_STATUS";
const static char PERMISSION_NAME_123[] = "ohos.permission.GET_DISPOSED_APP_STATUS";
const static char PERMISSION_NAME_124[] = "ohos.permission.ACCESS_DLP_FILE";
const static char PERMISSION_NAME_125[] = "ohos.permission.PROVISIONING_MESSAGE";
const static char PERMISSION_NAME_126[] = "ohos.permission.ACCESS_SYSTEM_SETTINGS";
const static char PERMISSION_NAME_127[] = "ohos.permission.ABILITY_BACKGROUND_COMMUNICATION";
const static char PERMISSION_NAME_128[] = "ohos.permission.securityguard.REPORT_SECURITY_INFO";
const static char PERMISSION_NAME_129[] = "ohos.permission.securityguard.REQUEST_SECURITY_MODEL_RESULT";
const static char PERMISSION_NAME_130[] = "ohos.permission.securityguard.REQUEST_SECURITY_EVENT_INFO";
const static char PERMISSION_NAME_131[] = "ohos.permission.ACCESS_CERT_MANAGER_INTERNAL";
const static char PERMISSION_NAME_132[] = "ohos.permission.ACCESS_CERT_MANAGER";
const static char PERMISSION_NAME_133[] = "ohos.permission.GET_LOCAL_ACCOUNTS";
const static char PERMISSION_NAME_134[] = "ohos.permission.MANAGE_DISTRIBUTED_ACCOUNTS";
const static char PERMISSION_NAME_135[] = "ohos.permission.GET_DISTRIBUTED_ACCOUNTS";
const static char PERMISSION_NAME_136[] = "ohos.permission.READ_ACCESSIBILITY_CONFIG";
const static char PERMISSION_NAME_137[] = "ohos.permission.WRITE_ACCESSIBILITY_CONFIG";
const static char PERMISSION_NAME_138[] = "ohos.permission.cli.WRITE_ACCESSIBILITY_CONFIG_VISION";
const static char PERMISSION_NAME_139[] = "ohos.permission.cli.READ_ACCESSIBILITY_CONFIG_VISION";
const static char PERMISSION_NAME_140[] = "ohos.permission.cli.WRITE_ACCESSIBILITY_CONFIG_HEARING";
const static char PERMISSION_NAME_141[] = "ohos.permission.cli.READ_ACCESSIBILITY_CONFIG_HEARING";
const static char PERMISSION_NAME_142[] = "ohos.permission.cli.WRITE_ACCESSIBILITY_CONFIG_ACTION";
const static char PERMISSION_NAME_143[] = "ohos.permission.cli.READ_ACCESSIBILITY_CONFIG_ACTION";
const static char PERMISSION_NAME_144[] = "ohos.permission.ACCESS_PUSH_SERVICE";
const static char PERMISSION_NAME_145[] = "ohos.permission.MANAGE_AUDIO_CONFIG";
const static char PERMISSION_NAME_146[] = "ohos.permission.MANAGE_CAMERA_CONFIG";
const static char PERMISSION_NAME_147[] = "ohos.permission.CAMERA_CONTROL";
const static char PERMISSION_NAME_148[] = "ohos.permission.RECEIVER_STARTUP_COMPLETED";
const static char PERMISSION_NAME_149[] = "ohos.permission.START_INVISIBLE_ABILITY";
const static char PERMISSION_NAME_150[] = "ohos.permission.START_ABILITIES_FROM_BACKGROUND";
const static char PERMISSION_NAME_151[] = "ohos.permission.INTERNET";
const static char PERMISSION_NAME_152[] = "ohos.permission.GET_APP_DOMAIN_BUNDLE_INFO";
const static char PERMISSION_NAME_153[] = "ohos.permission.DISTRIBUTED_SOFTBUS_CENTER";
const static char PERMISSION_NAME_154[] = "ohos.permission.PRIVACY_WINDOW";
const static char PERMISSION_NAME_155[] = "ohos.permission.MANAGE_ENTERPRISE_DEVICE_ADMIN";
const static char PERMISSION_NAME_156[] = "ohos.permission.ENTERPRISE_ACTIVATE_DEVICE_ADMIN";
const static char PERMISSION_NAME_157[] = "ohos.permission.ENTERPRISE_MANAGE_LOCAL_ACCOUNTS";
const static char PERMISSION_NAME_158[] = "ohos.permission.ENTERPRISE_INTERACT_ACROSS_LOCAL_ACCOUNTS";
const static char PERMISSION_NAME_159[] = "ohos.permission.SET_ENTERPRISE_INFO";
const static char PERMISSION_NAME_160[] = "ohos.permission.ACCESS_BUNDLE_DIR";
const static char PERMISSION_NAME_161[] = "ohos.permission.ENTERPRISE_SUBSCRIBE_MANAGED_EVENT";
const static char PERMISSION_NAME_162[] = "ohos.permission.ENTERPRISE_SET_DATETIME";
const static char PERMISSION_NAME_163[] = "ohos.permission.ENTERPRISE_OPERATE_DEVICE";
const static char PERMISSION_NAME_164[] = "ohos.permission.ENTERPRISE_ADMIN_MANAGE";
const static char PERMISSION_NAME_165[] = "ohos.permission.ENTERPRISE_CONFIG";
const static char PERMISSION_NAME_166[] = "ohos.permission.DUMP";
const static char PERMISSION_NAME_167[] = "ohos.permission.ACCESS_AUTH_RESPOOL";
const static char PERMISSION_NAME_168[] = "ohos.permission.ENFORCE_USER_IDM";
const static char PERMISSION_NAME_169[] = "ohos.permission.MANAGE_MEDIA_RESOURCES";
const static char PERMISSION_NAME_170[] = "ohos.permission.SET_ABILITY_CONTROLLER";
const static char PERMISSION_NAME_171[] = "ohos.permission.MANAGE_MISSIONS";
const static char PERMISSION_NAME_172[] = "ohos.permission.GET_PHONE_NUMBERS";
const static char PERMISSION_NAME_173[] = "ohos.permission.UPDATE_MIGRATE";
const static char PERMISSION_NAME_174[] = "ohos.permission.CLOUDFILE_SYNC_MANAGER";
const static char PERMISSION_NAME_175[] = "ohos.permission.CLOUDFILE_SYNC";
const static char PERMISSION_NAME_176[] = "ohos.permission.MANAGE_NET_STRATEGY";
const static char PERMISSION_NAME_177[] = "ohos.permission.GET_NETWORK_STATS";
const static char PERMISSION_NAME_178[] = "ohos.permission.MANAGE_VPN";
const static char PERMISSION_NAME_179[] = "ohos.permission.NETSYS_INTERNAL";
const static char PERMISSION_NAME_180[] = "ohos.permission.READ_HIVIEW_SYSTEM";
const static char PERMISSION_NAME_181[] = "ohos.permission.WRITE_HIVIEW_SYSTEM";
const static char PERMISSION_NAME_182[] = "ohos.permission.ENTERPRISE_GET_DEVICE_INFO";
const static char PERMISSION_NAME_183[] = "ohos.permission.ENTERPRISE_RESET_DEVICE";
const static char PERMISSION_NAME_184[] = "ohos.permission.ENTERPRISE_SET_WIFI";
const static char PERMISSION_NAME_185[] = "ohos.permission.ENTERPRISE_GET_NETWORK_INFO";
const static char PERMISSION_NAME_186[] = "ohos.permission.ENTERPRISE_SET_ACCOUNT_POLICY";
const static char PERMISSION_NAME_187[] = "ohos.permission.ENTERPRISE_SET_BUNDLE_INSTALL_POLICY";
const static char PERMISSION_NAME_188[] = "ohos.permission.ENTERPRISE_SET_NETWORK";
const static char PERMISSION_NAME_189[] = "ohos.permission.ENTERPRISE_MANAGE_SET_APP_RUNNING_POLICY";
const static char PERMISSION_NAME_190[] = "ohos.permission.ENTERPRISE_SET_SCREENOFF_TIME";
const static char PERMISSION_NAME_191[] = "ohos.permission.ENTERPRISE_GET_SETTINGS";
const static char PERMISSION_NAME_192[] = "ohos.permission.ENTERPRISE_INSTALL_BUNDLE";
const static char PERMISSION_NAME_193[] = "ohos.permission.ENTERPRISE_MANAGE_CERTIFICATE";
const static char PERMISSION_NAME_194[] = "ohos.permission.ENTERPRISE_RESTRICT_POLICY";
const static char PERMISSION_NAME_195[] = "ohos.permission.ENTERPRISE_MANAGE_USB";
const static char PERMISSION_NAME_196[] = "ohos.permission.ENTERPRISE_MANAGE_NETWORK";
const static char PERMISSION_NAME_197[] = "ohos.permission.ENTERPRISE_SET_BROWSER_POLICY";
const static char PERMISSION_NAME_198[] = "ohos.permission.READ_APP_PUSH_DATA";
const static char PERMISSION_NAME_199[] = "ohos.permission.WRITE_APP_PUSH_DATA";
const static char PERMISSION_NAME_200[] = "ohos.permission.ACCESS_SERVICE_DM";
const static char PERMISSION_NAME_201[] = "ohos.permission.RUN_ANY_CODE";
const static char PERMISSION_NAME_202[] = "ohos.permission.PUBLISH_SYSTEM_COMMON_EVENT";
const static char PERMISSION_NAME_203[] = "ohos.permission.ACCESS_SCREEN_LOCK_INNER";
const static char PERMISSION_NAME_204[] = "ohos.permission.PRINT";
const static char PERMISSION_NAME_205[] = "ohos.permission.MANAGE_PRINT_JOB";
const static char PERMISSION_NAME_206[] = "ohos.permission.ENTERPRISE_MANAGE_PRINT";
const static char PERMISSION_NAME_207[] = "ohos.permission.PRINTER_DRIVER";
const static char PERMISSION_NAME_208[] = "ohos.permission.CHANGE_OVERLAY_ENABLED_STATE";
const static char PERMISSION_NAME_209[] = "ohos.permission.CONNECT_CELLULAR_CALL_SERVICE";
const static char PERMISSION_NAME_210[] = "ohos.permission.CONNECT_IMS_SERVICE";
const static char PERMISSION_NAME_211[] = "ohos.permission.ACCESS_SENSING_WITH_ULTRASOUND";
const static char PERMISSION_NAME_212[] = "ohos.permission.PROXY_AUTHORIZATION_URI";
const static char PERMISSION_NAME_213[] = "ohos.permission.INSTALL_ENTERPRISE_BUNDLE";
const static char PERMISSION_NAME_214[] = "ohos.permission.ACCESS_CAST_ENGINE_MIRROR";
const static char PERMISSION_NAME_215[] = "ohos.permission.ACCESS_CAST_ENGINE_STREAM";
const static char PERMISSION_NAME_216[] = "ohos.permission.CLOUDDATA_CONFIG";
const static char PERMISSION_NAME_217[] = "ohos.permission.DEVICE_STANDBY_EXEMPTION";
const static char PERMISSION_NAME_218[] = "ohos.permission.PERCEIVE_SMART_POWER_SCENARIO";
const static char PERMISSION_NAME_219[] = "ohos.permission.RESTRICT_APPLICATION_ACTIVE";
const static char PERMISSION_NAME_220[] = "ohos.permission.MANAGE_SENSOR";
const static char PERMISSION_NAME_221[] = "ohos.permission.UPLOAD_SESSION_MANAGER";
const static char PERMISSION_NAME_222[] = "ohos.permission.PREPARE_APP_TERMINATE";
const static char PERMISSION_NAME_223[] = "ohos.permission.MANAGE_ECOLOGICAL_RULE";
const static char PERMISSION_NAME_224[] = "ohos.permission.GET_SCENE_CODE";
const static char PERMISSION_NAME_225[] = "ohos.permission.FILE_GUARD_MANAGER";
const static char PERMISSION_NAME_226[] = "ohos.permission.SET_FILE_GUARD_POLICY";
const static char PERMISSION_NAME_227[] = "ohos.permission.FILE_GUARD_FILE_WRITE";
const static char PERMISSION_NAME_228[] = "ohos.permission.ENTERPRISE_RECOVERY_KEY";
const static char PERMISSION_NAME_229[] = "ohos.permission.MANAGE_RECOVERY_KEY";
const static char PERMISSION_NAME_230[] = "ohos.permission.UTILIZE_RECOVERY_KEY";
const static char PERMISSION_NAME_231[] = "ohos.permission.GET_RECOVERY_KEY_BRIEF_INFORMATION";
const static char PERMISSION_NAME_232[] = "ohos.permission.MANAGE_FILE_ENCRYPTION";
const static char PERMISSION_NAME_233[] = "ohos.permission.securityguard.SET_MODEL_STATE";
const static char PERMISSION_NAME_234[] = "ohos.permission.hsdr.HSDR_ACCESS";
const static char PERMISSION_NAME_235[] = "ohos.permission.SUPPORT_USER_AUTH";
const static char PERMISSION_NAME_236[] = "ohos.permission.CAPTURE_VOICE_DOWNLINK_AUDIO";
const static char PERMISSION_NAME_237[] = "ohos.permission.MANAGE_INTELLIGENT_VOICE";
const static char PERMISSION_NAME_238[] = "ohos.permission.INSTALL_ENTERPRISE_MDM_BUNDLE";
const static char PERMISSION_NAME_239[] = "ohos.permission.INSTALL_ENTERPRISE_NORMAL_BUNDLE";
const static char PERMISSION_NAME_240[] = "ohos.permission.INSTALL_SELF_BUNDLE";
const static char PERMISSION_NAME_241[] = "ohos.permission.OBSERVE_FORM_RUNNING";
const static char PERMISSION_NAME_242[] = "ohos.permission.MANAGE_DEVICE_AUTH_CRED";
const static char PERMISSION_NAME_243[] = "ohos.permission.UNINSTALL_BUNDLE";
const static char PERMISSION_NAME_244[] = "ohos.permission.RECOVER_BUNDLE";
const static char PERMISSION_NAME_245[] = "ohos.permission.GET_DOMAIN_ACCOUNTS";
const static char PERMISSION_NAME_246[] = "ohos.permission.ACCESS_DDK_USB";
const static char PERMISSION_NAME_247[] = "ohos.permission.ACCESS_DDK_USB_SERIAL";
const static char PERMISSION_NAME_248[] = "ohos.permission.ACCESS_DDK_SCSI_PERIPHERAL";
const static char PERMISSION_NAME_249[] = "ohos.permission.ACCESS_EXTENSIONAL_DEVICE_DRIVER";
const static char PERMISSION_NAME_250[] = "ohos.permission.ACCESS_DDK_DRIVERS";
const static char PERMISSION_NAME_251[] = "ohos.permission.AGENT_REQUIRE_FORM";
const static char PERMISSION_NAME_252[] = "ohos.permission.SYSTEM_LIGHT_CONTROL";
const static char PERMISSION_NAME_253[] = "ohos.permission.MANAGE_FINGERPRINT_AUTH";
const static char PERMISSION_NAME_254[] = "ohos.permission.ENTERPRISE_MANAGE_SYSTEM";
const static char PERMISSION_NAME_255[] = "ohos.permission.ENTERPRISE_MANAGE_SETTINGS";
const static char PERMISSION_NAME_256[] = "ohos.permission.ENTERPRISE_MANAGE_SECURITY";
const static char PERMISSION_NAME_257[] = "ohos.permission.ENTERPRISE_MANAGE_BLUETOOTH";
const static char PERMISSION_NAME_258[] = "ohos.permission.ENTERPRISE_MANAGE_WIFI";
const static char PERMISSION_NAME_259[] = "ohos.permission.ENTERPRISE_MANAGE_RESTRICTIONS";
const static char PERMISSION_NAME_260[] = "ohos.permission.ENTERPRISE_MANAGE_APPLICATION";
const static char PERMISSION_NAME_261[] = "ohos.permission.ENTERPRISE_MANAGE_LOCATION";
const static char PERMISSION_NAME_262[] = "ohos.permission.ENTERPRISE_REBOOT";
const static char PERMISSION_NAME_263[] = "ohos.permission.ENTERPRISE_LOCK_DEVICE";
const static char PERMISSION_NAME_264[] = "ohos.permission.ENTERPRISE_MANAGE_DELEGATED_POLICY";
const static char PERMISSION_NAME_265[] = "ohos.permission.ENTERPRISE_GET_ALL_BUNDLE_INFO";
const static char PERMISSION_NAME_266[] = "ohos.permission.ENTERPRISE_SET_USER_RESTRICTION";
const static char PERMISSION_NAME_267[] = "ohos.permission.ENTERPRISE_MANAGE_APN";
const static char PERMISSION_NAME_268[] = "ohos.permission.ENTERPRISE_MANAGE_TELEPHONY";
const static char PERMISSION_NAME_269[] = "ohos.permission.ENTERPRISE_SET_KIOSK";
const static char PERMISSION_NAME_270[] = "ohos.permission.ENTERPRISE_SET_WALLPAPER";
const static char PERMISSION_NAME_271[] = "ohos.permission.PUBLISH_ENTERPRISE_POLICY_EVENT";
const static char PERMISSION_NAME_272[] = "ohos.permission.RECEIVE_ENTERPRISE_POLICY_EVENT";
const static char PERMISSION_NAME_273[] = "ohos.permission.PERSONAL_MANAGE_RESTRICTIONS";
const static char PERMISSION_NAME_274[] = "ohos.permission.START_PROVISIONING_MESSAGE";
const static char PERMISSION_NAME_275[] = "ohos.permission.SET_UNREMOVABLE_NOTIFICATION";
const static char PERMISSION_NAME_276[] = "ohos.permission.QUERY_ACCESSIBILITY_ELEMENT";
const static char PERMISSION_NAME_277[] = "ohos.permission.ACTIVATE_THEME_PACKAGE";
const static char PERMISSION_NAME_278[] = "ohos.permission.ATTEST_KEY";
const static char PERMISSION_NAME_279[] = "ohos.permission.WAKEUP_VOICE";
const static char PERMISSION_NAME_280[] = "ohos.permission.WAKEUP_VISION";
const static char PERMISSION_NAME_281[] = "ohos.permission.ENABLE_DISTRIBUTED_HARDWARE";
const static char PERMISSION_NAME_282[] = "ohos.permission.ACCESS_DISTRIBUTED_HARDWARE";
const static char PERMISSION_NAME_283[] = "ohos.permission.INSTANTSHARE_SWITCH_CONTROL";
const static char PERMISSION_NAME_284[] = "ohos.permission.ACCESS_INSTANTSHARE_SERVICE";
const static char PERMISSION_NAME_285[] = "ohos.permission.ACCESS_INSTANTSHARE_PRIVATE_ABILITY";
const static char PERMISSION_NAME_286[] = "ohos.permission.SECURE_PASTE";
const static char PERMISSION_NAME_287[] = "ohos.permission.ACCESS_MCP_AUTHORIZATION";
const static char PERMISSION_NAME_288[] = "ohos.permission.GET_BUNDLE_RESOURCES";
const static char PERMISSION_NAME_289[] = "ohos.permission.SET_CODE_PROTECT_INFO";
const static char PERMISSION_NAME_290[] = "ohos.permission.SET_ADVANCED_SECURITY_MODE";
const static char PERMISSION_NAME_291[] = "ohos.permission.SET_DEVELOPER_MODE";
const static char PERMISSION_NAME_292[] = "ohos.permission.RUN_DYN_CODE";
const static char PERMISSION_NAME_293[] = "ohos.permission.COOPERATE_MANAGER";
const static char PERMISSION_NAME_294[] = "ohos.permission.PERCEIVE_TRAIL";
const static char PERMISSION_NAME_295[] = "ohos.permission.DISABLE_PERMISSION_DIALOG";
const static char PERMISSION_NAME_296[] = "ohos.permission.EXECUTE_INSIGHT_INTENT";
const static char PERMISSION_NAME_297[] = "ohos.permission.MANAGE_ACTIVATION_LOCK";
const static char PERMISSION_NAME_298[] = "ohos.permission.VERIFY_ACTIVATION_LOCK";
const static char PERMISSION_NAME_299[] = "ohos.permission.MANAGE_PRIVATE_PHOTOS";
const static char PERMISSION_NAME_300[] = "ohos.permission.ACCESS_OUC";
const static char PERMISSION_NAME_301[] = "ohos.permission.TRUSTED_RING_HASH_DATA_PERMISSION";
const static char PERMISSION_NAME_302[] = "ohos.permission.MANAGE_TRUSTED_RING";
const static char PERMISSION_NAME_303[] = "ohos.permission.USE_TRUSTED_RING";
const static char PERMISSION_NAME_304[] = "ohos.permission.INPUT_CONTROL_DISPATCHING";
const static char PERMISSION_NAME_305[] = "ohos.permission.INTERCEPT_INPUT_EVENT";
const static char PERMISSION_NAME_306[] = "ohos.permission.LAUNCH_SPAMSHIELD_PAGE";
const static char PERMISSION_NAME_307[] = "ohos.permission.ACCESS_SPAMSHIELD_SERVICE";
const static char PERMISSION_NAME_308[] = "ohos.permission.ACCESS_SECURITY_PRIVACY_CENTER";
const static char PERMISSION_NAME_309[] = "ohos.permission.GET_SECURITY_PRIVACY_ADVICE";
const static char PERMISSION_NAME_310[] = "ohos.permission.SET_SECURITY_PRIVACY_ADVICE";
const static char PERMISSION_NAME_311[] = "ohos.permission.USE_SECURITY_PRIVACY_MESSAGER";
const static char PERMISSION_NAME_312[] = "ohos.permission.EXEMPT_PRIVACY_INDICATOR";
const static char PERMISSION_NAME_313[] = "ohos.permission.EXEMPT_CAMERA_PRIVACY_INDICATOR";
const static char PERMISSION_NAME_314[] = "ohos.permission.ACCESS_CONFIDENTIAL_COMPUTING_ZONE";
const static char PERMISSION_NAME_315[] = "ohos.permission.SYNC_ASSET_BETWEEN_TRUSTED_ACCOUNT";
const static char PERMISSION_NAME_316[] = "ohos.permission.EXEMPT_MICROPHONE_PRIVACY_INDICATOR";
const static char PERMISSION_NAME_317[] = "ohos.permission.EXEMPT_LOCATION_PRIVACY_INDICATOR";
const static char PERMISSION_NAME_318[] = "ohos.permission.GET_SUPER_PRIVACY";
const static char PERMISSION_NAME_319[] = "ohos.permission.SET_SUPER_PRIVACY";
const static char PERMISSION_NAME_320[] = "ohos.permission.RECORD_VOICE_CALL";
const static char PERMISSION_NAME_321[] = "ohos.permission.MANAGE_APP_INSTALL_INFO";
const static char PERMISSION_NAME_322[] = "ohos.permission.MANAGE_APP_UNINSTALL";
const static char PERMISSION_NAME_323[] = "ohos.permission.RECEIVE_APP_INSTALL_INFO_CHANGE";
const static char PERMISSION_NAME_324[] = "ohos.permission.ACCESS_ADVANCED_SECURITY_MODE";
const static char PERMISSION_NAME_325[] = "ohos.permission.STORE_PERSISTENT_DATA";
const static char PERMISSION_NAME_326[] = "ohos.permission.ACCESS_HIVIEWX";
const static char PERMISSION_NAME_327[] = "ohos.permission.ACCESS_PASSWORDVAULT_ABILITY";
const static char PERMISSION_NAME_328[] = "ohos.permission.ACCESS_TEXTAUTOFILL_ABILITY";
const static char PERMISSION_NAME_329[] = "ohos.permission.ACCESS_LOWPOWER_MANAGER";
const static char PERMISSION_NAME_330[] = "ohos.permission.ACCESS_DDK_HID";
const static char PERMISSION_NAME_331[] = "ohos.permission.MANAGE_APP_BOOT";
const static char PERMISSION_NAME_332[] = "ohos.permission.ACCESS_HIVIEWCARE";
const static char PERMISSION_NAME_333[] = "ohos.permission.CONNECT_UI_EXTENSION_ABILITY";
const static char PERMISSION_NAME_334[] = "ohos.permission.FILE_ACCESS_PERSIST";
const static char PERMISSION_NAME_335[] = "ohos.permission.SET_SANDBOX_POLICY";
const static char PERMISSION_NAME_336[] = "ohos.permission.CHECK_SANDBOX_POLICY";
const static char PERMISSION_NAME_337[] = "ohos.permission.ACCESS_ACCOUNT_KIT_SERVICE";
const static char PERMISSION_NAME_338[] = "ohos.permission.REQUEST_ANONYMOUS_ATTEST";
const static char PERMISSION_NAME_339[] = "ohos.permission.ACCESS_ACCOUNT_KIT_UI";
const static char PERMISSION_NAME_340[] = "ohos.permission.START_RECENT_ABILITY";
const static char PERMISSION_NAME_341[] = "ohos.permission.READ_CLOUD_SYNC_CONFIG";
const static char PERMISSION_NAME_342[] = "ohos.permission.MANAGE_CLOUD_SYNC_CONFIG";
const static char PERMISSION_NAME_343[] = "ohos.permission.ACCESS_FINDDEVICE";
const static char PERMISSION_NAME_344[] = "ohos.permission.MANAGE_FINDSERVICE";
const static char PERMISSION_NAME_345[] = "ohos.permission.TRIGGER_ACTIVATIONLOCK";
const static char PERMISSION_NAME_346[] = "ohos.permission.MANAGE_USB_CONFIG";
const static char PERMISSION_NAME_347[] = "ohos.permission.WRITE_PRIVACY_PUSH_DATA";
const static char PERMISSION_NAME_348[] = "ohos.permission.READ_PRIVACY_PUSH_DATA";
const static char PERMISSION_NAME_349[] = "ohos.permission.ACCESS_STATUSBAR_ICON";
const static char PERMISSION_NAME_350[] = "ohos.permission.START_SYSTEM_DIALOG";
const static char PERMISSION_NAME_351[] = "ohos.permission.MANAGE_SYSTEM_AUDIO_EFFECTS";
const static char PERMISSION_NAME_352[] = "ohos.permission.MANAGE_HAP_TOKENID";
const static char PERMISSION_NAME_353[] = "ohos.permission.REPORT_RESOURCE_SCHEDULE_EVENT";
const static char PERMISSION_NAME_354[] = "ohos.permission.SEND_TASK_COMPLETE_EVENT";
const static char PERMISSION_NAME_355[] = "ohos.permission.GET_SUSPEND_STATE";
const static char PERMISSION_NAME_356[] = "ohos.permission.MANAGE_APP_BOOT_INTERNAL";
const static char PERMISSION_NAME_357[] = "ohos.permission.REGISTER_APP_DEBUG_LISTENER";
const static char PERMISSION_NAME_358[] = "ohos.permission.ATTACH_APP_DEBUG";
const static char PERMISSION_NAME_359[] = "ohos.permission.INSTALL_SANDBOX_BUNDLE";
const static char PERMISSION_NAME_360[] = "ohos.permission.UNINSTALL_SANDBOX_BUNDLE";
const static char PERMISSION_NAME_361[] = "ohos.permission.INSTALL_QUICK_FIX_BUNDLE";
const static char PERMISSION_NAME_362[] = "ohos.permission.UNINSTALL_QUICK_FIX_BUNDLE";
const static char PERMISSION_NAME_363[] = "ohos.permission.QUERY_TRUSTED_RING_USER_INFO";
const static char PERMISSION_NAME_364[] = "ohos.permission.GET_BLUETOOTH_LOCAL_MAC";
const static char PERMISSION_NAME_365[] = "ohos.permission.MANAGE_NEARLINK";
const static char PERMISSION_NAME_366[] = "ohos.permission.GET_NEARLINK_LOCAL_MAC";
const static char PERMISSION_NAME_367[] = "ohos.permission.MANAGE_UWB";
const static char PERMISSION_NAME_368[] = "ohos.permission.USE_UWB_RANGING";
const static char PERMISSION_NAME_369[] = "ohos.permission.ACCESS_PROTOCOL_DFX_DATA";
const static char PERMISSION_NAME_370[] = "ohos.permission.ACCESS_PROTOCOL_DFX_STATE";
const static char PERMISSION_NAME_371[] = "ohos.permission.ACCESS_CMAP_SERVICE";
const static char PERMISSION_NAME_372[] = "ohos.permission.MANAGE_RGM";
const static char PERMISSION_NAME_373[] = "ohos.permission.ALLOW_UPGRADE_GUIDE_ACCESS";
const static char PERMISSION_NAME_374[] = "ohos.permission.MANAGE_USER_ACCOUNT_INFO";
const static char PERMISSION_NAME_375[] = "ohos.permission.NOTIFY_DEBUG_ASSERT_RESULT";
const static char PERMISSION_NAME_376[] = "ohos.permission.ACCESS_AI_ABILITY";
const static char PERMISSION_NAME_377[] = "ohos.permission.READ_HEALTH_MOTION";
const static char PERMISSION_NAME_378[] = "ohos.permission.hsdr.REQUEST_HSDR";
const static char PERMISSION_NAME_379[] = "ohos.permission.REQUEST_DISABLE_NOTIFICATION";
const static char PERMISSION_NAME_380[] = "ohos.permission.ACCESS_PRIVATE_SPACE_MANAGER";
const static char PERMISSION_NAME_381[] = "ohos.permission.ACCESS_PRIVATE_SPACE_PASSWORD_PROTECT";
const static char PERMISSION_NAME_382[] = "ohos.permission.QUERY_PASSWORD_VAULT_DATA";
const static char PERMISSION_NAME_383[] = "ohos.permission.SUBSCRIBE_NOTIFICATION_WINDOW_STATE";
const static char PERMISSION_NAME_384[] = "ohos.permission.STORAGE_MANAGER_CRYPT";
const static char PERMISSION_NAME_385[] = "ohos.permission.MONITOR_DEVICE_NETWORK_STATE";
const static char PERMISSION_NAME_386[] = "ohos.permission.CHANGE_DISPLAYMODE";
const static char PERMISSION_NAME_387[] = "ohos.permission.ACCESS_MEDIALIB_THUMB_DB";
const static char PERMISSION_NAME_388[] = "ohos.permission.MIGRATE_DATA";
const static char PERMISSION_NAME_389[] = "ohos.permission.ACCESS_DYNAMIC_ICON";
const static char PERMISSION_NAME_390[] = "ohos.permission.CHANGE_BUNDLE_UNINSTALL_STATE";
const static char PERMISSION_NAME_391[] = "ohos.permission.MANAGE_STYLUS_EVENT";
const static char PERMISSION_NAME_392[] = "ohos.permission.STYLUS_FRAME_BOOST";
const static char PERMISSION_NAME_393[] = "ohos.permission.ACCESS_SERVICE_NAVIGATION_INFO";
const static char PERMISSION_NAME_394[] = "ohos.permission.READ_ACCOUNT_LOGIN_STATE";
const static char PERMISSION_NAME_395[] = "ohos.permission.WRITE_ACCOUNT_LOGIN_STATE";
const static char PERMISSION_NAME_396[] = "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS_AS_USER";
const static char PERMISSION_NAME_397[] = "ohos.permission.READ_FINDSERVICE";
const static char PERMISSION_NAME_398[] = "ohos.permission.GET_NEARLINK_PEER_MAC";
const static char PERMISSION_NAME_399[] = "ohos.permission.SYNC_PROFILE_DP";
const static char PERMISSION_NAME_400[] = "ohos.permission.ACCESS_SERVICE_DP";
const static char PERMISSION_NAME_401[] = "ohos.permission.GET_PRIVACY_INDICATOR";
const static char PERMISSION_NAME_402[] = "ohos.permission.SET_PRIVACY_INDICATOR";
const static char PERMISSION_NAME_403[] = "ohos.permission.EXEMPT_PRIVACY_SECURITY_CENTER";
const static char PERMISSION_NAME_404[] = "ohos.permission.ACCESS_LEARN_MORE_DIALOG";
const static char PERMISSION_NAME_405[] = "ohos.permission.WRITE_PROTECTION_ADVICE_POLICY";
const static char PERMISSION_NAME_406[] = "ohos.permission.READ_PROTECTION_ADVICE_POLICY";
const static char PERMISSION_NAME_407[] = "ohos.permission.USE_FRAUD_MESSAGES_PICKER";
const static char PERMISSION_NAME_408[] = "ohos.permission.USE_FRAUD_CALL_LOG_PICKER";
const static char PERMISSION_NAME_409[] = "ohos.permission.USE_FRAUD_APP_PICKER";
const static char PERMISSION_NAME_410[] = "ohos.permission.PROXY_MESSAGE_AUTH";
const static char PERMISSION_NAME_411[] = "ohos.permission.GET_BLUETOOTH_PEERS_MAC";
const static char PERMISSION_NAME_412[] = "ohos.permission.PERSISTENT_BLUETOOTH_PEERS_MAC";
const static char PERMISSION_NAME_413[] = "ohos.permission.WRITE_GTOKEN_POLICY";
const static char PERMISSION_NAME_414[] = "ohos.permission.READ_GTOKEN_POLICY";
const static char PERMISSION_NAME_415[] = "ohos.permission.ENABLE_PROFILER";
const static char PERMISSION_NAME_416[] = "ohos.permission.USE_CLOUD_DRIVE_SERVICE";
const static char PERMISSION_NAME_417[] = "ohos.permission.USE_CLOUD_BACKUP_SERVICE";
const static char PERMISSION_NAME_418[] = "ohos.permission.USE_CLOUD_COMMON_SERVICE";
const static char PERMISSION_NAME_419[] = "ohos.permission.START_DLP_CRED";
const static char PERMISSION_NAME_420[] = "ohos.permission.START_SHORTCUT";
const static char PERMISSION_NAME_421[] = "ohos.permission.SET_PROCESS_CACHE_STATE";
const static char PERMISSION_NAME_422[] = "ohos.permission.GRANT_URI_PERMISSION_PRIVILEGED";
const static char PERMISSION_NAME_423[] = "ohos.permission.UPDATE_APP_CONFIGURATION";
const static char PERMISSION_NAME_424[] = "ohos.permission.MANAGE_SYSTEM_ABILITY";
const static char PERMISSION_NAME_425[] = "ohos.permission.ACCESS_EXT_SYSTEM_ABILITY";
const static char PERMISSION_NAME_426[] = "ohos.permission.GET_ACCOUNT_MINORS_INFO";
const static char PERMISSION_NAME_427[] = "ohos.permission.ACCESS_LOCAL_THEME";
const static char PERMISSION_NAME_428[] = "ohos.permission.ACCESS_SHADER_CACHE_DIR";
const static char PERMISSION_NAME_429[] = "ohos.permission.INSTALL_CLONE_BUNDLE";
const static char PERMISSION_NAME_430[] = "ohos.permission.UNINSTALL_CLONE_BUNDLE";
const static char PERMISSION_NAME_431[] = "ohos.permission.ACCESS_SEARCH_SERVICE";
const static char PERMISSION_NAME_432[] = "ohos.permission.ACCESS_SCREEN_LOCK";
const static char PERMISSION_NAME_433[] = "ohos.permission.UPDATE_CALENDAR_RRULE";
const static char PERMISSION_NAME_434[] = "ohos.permission.CONNECT_FORM_EXTENSION";
const static char PERMISSION_NAME_435[] = "ohos.permission.CONNECT_WORK_SCHEDULER_EXTENSION";
const static char PERMISSION_NAME_436[] = "ohos.permission.CONNECT_INPUT_METHOD_EXTENSION";
const static char PERMISSION_NAME_437[] = "ohos.permission.CONNECT_ACCESSIBILITY_EXTENSION";
const static char PERMISSION_NAME_438[] = "ohos.permission.CONNECT_STATIC_SUBSCRIBER_EXTENSION";
const static char PERMISSION_NAME_439[] = "ohos.permission.CONNECT_WALLPAPER_EXTENSION";
const static char PERMISSION_NAME_440[] = "ohos.permission.CONNECT_BACKUP_EXTENSION";
const static char PERMISSION_NAME_441[] = "ohos.permission.CONNECT_ENTERPRISE_ADMIN_EXTENSION";
const static char PERMISSION_NAME_442[] = "ohos.permission.CONNECT_FILE_ACCESS_EXTENSION";
const static char PERMISSION_NAME_443[] = "ohos.permission.CONNECT_PRINT_EXTENSION";
const static char PERMISSION_NAME_444[] = "ohos.permission.CONNECT_DRIVER_EXTENSION";
const static char PERMISSION_NAME_445[] = "ohos.permission.CONNECT_APP_ACCOUNT_AUTHORIZATION_EXTENSION";
const static char PERMISSION_NAME_446[] = "ohos.permission.CONNECT_REMOTE_NOTIFICATION_EXTENSION";
const static char PERMISSION_NAME_447[] = "ohos.permission.CONNECT_REMOTE_LOCATION_EXTENSION";
const static char PERMISSION_NAME_448[] = "ohos.permission.CONNECT_VPN_EXTENSION";
const static char PERMISSION_NAME_449[] = "ohos.permission.KILL_PROCESS_DEPENDED_ON_ARKWEB";
const static char PERMISSION_NAME_450[] = "ohos.permission.CONTROL_LOCATION_SWITCH";
const static char PERMISSION_NAME_451[] = "ohos.permission.cli.CONTROL_LOCATION_SWITCH";
const static char PERMISSION_NAME_452[] = "ohos.permission.ACCESS_SCAN_SERVICE";
const static char PERMISSION_NAME_453[] = "ohos.permission.MOCK_LOCATION";
const static char PERMISSION_NAME_454[] = "ohos.permission.MICROPHONE_CONTROL";
const static char PERMISSION_NAME_455[] = "ohos.permission.RECEIVE_BMS_BROKER_MESSAGES";
const static char PERMISSION_NAME_456[] = "ohos.permission.RECEIVE_FUSION_MESSAGES";
const static char PERMISSION_NAME_457[] = "ohos.permission.ACCESS_FUSION_MANAGER";
const static char PERMISSION_NAME_458[] = "ohos.permission.ACCESS_AMS_FROM_FUSION";
const static char PERMISSION_NAME_459[] = "ohos.permission.PUBLISH_LOCATION_EVENT";
const static char PERMISSION_NAME_460[] = "ohos.permission.ACCESS_MULTICORE_HYBRID_ABILITY";
const static char PERMISSION_NAME_461[] = "ohos.permission.START_RESTORE_NOTIFICATION";
const static char PERMISSION_NAME_462[] = "ohos.permission.cli.SET_HOTSPOT";
const static char PERMISSION_NAME_463[] = "ohos.permission.cli.GET_HOTSPOT";
const static char PERMISSION_NAME_464[] = "ohos.permission.RESTORE_END_NOTIFICATION";
const static char PERMISSION_NAME_465[] = "ohos.permission.INSTALL_INTERNALTESTING_BUNDLE";
const static char PERMISSION_NAME_466[] = "ohos.permission.ACCESS_ANALYTICS";
const static char PERMISSION_NAME_467[] = "ohos.permission.GET_TELEPHONY_ESIM_STATE";
const static char PERMISSION_NAME_468[] = "ohos.permission.SET_TELEPHONY_ESIM_STATE";
const static char PERMISSION_NAME_469[] = "ohos.permission.SET_TELEPHONY_ESIM_STATE_OPEN";
const static char PERMISSION_NAME_470[] = "ohos.permission.CAMERA_BACKGROUND";
const static char PERMISSION_NAME_471[] = "ohos.permission.ACCESS_VIRTUAL_KEYBOARD";
const static char PERMISSION_NAME_472[] = "ohos.permission.ACCESS_APP_INSTALL_DIR";
const static char PERMISSION_NAME_473[] = "ohos.permission.MANAGE_UDMF_APP_SHARE_OPTION";
const static char PERMISSION_NAME_474[] = "ohos.permission.MANAGE_PASTEBOARD_APP_SHARE_OPTION";
const static char PERMISSION_NAME_475[] = "ohos.permission.EXEMPT_CAPTURE_SCREEN_AUTHORIZE";
const static char PERMISSION_NAME_476[] = "ohos.permission.WATCH_READ_EMERGENCY_INFO";
const static char PERMISSION_NAME_477[] = "ohos.permission.WATCH_WRITE_EMERGENCY_INFO";
const static char PERMISSION_NAME_478[] = "ohos.permission.WATCH_START_SOS_SERVICE";
const static char PERMISSION_NAME_479[] = "ohos.permission.PRELOAD_FILE";
const static char PERMISSION_NAME_480[] = "ohos.permission.INPUT_KEYBOARD_CONTROLLER";
const static char PERMISSION_NAME_481[] = "ohos.permission.SET_ABILITY_INSTANCE_INFO";
const static char PERMISSION_NAME_482[] = "ohos.permission.VIRTUAL_KEYBOARD_WINDOW";
const static char PERMISSION_NAME_483[] = "ohos.permission.CONNECT_ASSET_ACCELERATION_EXTENSION";
const static char PERMISSION_NAME_484[] = "ohos.permission.GET_FAMILY_INFO";
const static char PERMISSION_NAME_485[] = "ohos.permission.GET_PAGE_INFO";
const static char PERMISSION_NAME_486[] = "ohos.permission.ACCESS_VIRTUAL_SCREEN";
const static char PERMISSION_NAME_487[] = "ohos.permission.ACCESS_ACCOUNT_RECOMMENDATION_DATA";
const static char PERMISSION_NAME_488[] = "ohos.permission.CONTROL_SVC_CMD";
const static char PERMISSION_NAME_489[] = "ohos.permission.ACCESS_DEVAUTH_CRED_MGR";
const static char PERMISSION_NAME_490[] = "ohos.permission.ACCESS_DEVAUTH_CRED_PRIVILEGE";
const static char PERMISSION_NAME_491[] = "ohos.permission.ACCESS_DEVAUTH_CRED_AUTH";
const static char PERMISSION_NAME_492[] = "ohos.permission.INSTALL_PLUGIN_BUNDLE";
const static char PERMISSION_NAME_493[] = "ohos.permission.UNINSTALL_PLUGIN_BUNDLE";
const static char PERMISSION_NAME_494[] = "ohos.permission.kernel.SUPPORT_PLUGIN";
const static char PERMISSION_NAME_495[] = "ohos.permission.FOWNER";
const static char PERMISSION_NAME_496[] = "ohos.permission.ACCESS_TRUST_LIST_OOBE_MANAGER";
const static char PERMISSION_NAME_497[] = "ohos.permission.CHANGE_DEFAULT_APPLICATION";
const static char PERMISSION_NAME_498[] = "ohos.permission.CUSTOM_SANDBOX";
const static char PERMISSION_NAME_499[] = "ohos.permission.READ_SOUND_RECORD_IN_FILE_MANAGER";
const static char PERMISSION_NAME_500[] = "ohos.permission.WRITE_SOUND_RECORD_IN_FILE_MANAGER";
const static char PERMISSION_NAME_501[] = "ohos.permission.FILE_TRANSFER_OPERATION";
const static char PERMISSION_NAME_502[] = "ohos.permission.FILE_TRANSFER_INFO_QUERY";
const static char PERMISSION_NAME_503[] = "ohos.permission.ENTERPRISE_MANAGE_LOCAL_PUBLICSPACES";
const static char PERMISSION_NAME_504[] = "ohos.permission.START_ENTERPRISE_PROVISIONING_NOTIFY";
const static char PERMISSION_NAME_505[] = "ohos.permission.ENTERPRISE_FILE_TRANSFER_AUDIT_POLICY_MANAGEMENT";
const static char PERMISSION_NAME_506[] = "ohos.permission.MANAGE_LOCAL_WORKSPACES";
const static char PERMISSION_NAME_507[] = "ohos.permission.QUERY_LOCAL_WORKSPACES";
const static char PERMISSION_NAME_508[] = "ohos.permission.MANAGE_LOCAL_EDUCATION_SPACES";
const static char PERMISSION_NAME_509[] = "ohos.permission.QUERY_LOCAL_EDUCATION_SPACES";
const static char PERMISSION_NAME_510[] = "ohos.permission.ACCESS_DLP_SERVICE";
const static char PERMISSION_NAME_511[] = "ohos.permission.CUSTOM_SCREEN_CAPTURE";
const static char PERMISSION_NAME_512[] = "ohos.permission.READ_HEALTH_DATA";
const static char PERMISSION_NAME_513[] = "ohos.permission.MEDIA_LOCATION";
const static char PERMISSION_NAME_514[] = "ohos.permission.ACTIVITY_MOTION";
const static char PERMISSION_NAME_515[] = "ohos.permission.WRITE_MEDIA";
const static char PERMISSION_NAME_516[] = "ohos.permission.DISTRIBUTED_DATASYNC";
const static char PERMISSION_NAME_517[] = "ohos.permission.LOCATION_IN_BACKGROUND";
const static char PERMISSION_NAME_518[] = "ohos.permission.LOCATION";
const static char PERMISSION_NAME_519[] = "ohos.permission.READ_MEDIA";
const static char PERMISSION_NAME_520[] = "ohos.permission.RECEIVE_MMS";
const static char PERMISSION_NAME_521[] = "ohos.permission.RECEIVE_SMS";
const static char PERMISSION_NAME_522[] = "ohos.permission.MANAGE_VOICEMAIL";
const static char PERMISSION_NAME_523[] = "ohos.permission.RECEIVE_WAP_MESSAGES";
const static char PERMISSION_NAME_524[] = "ohos.permission.MICROPHONE";
const static char PERMISSION_NAME_525[] = "ohos.permission.SEND_MESSAGES";
const static char PERMISSION_NAME_526[] = "ohos.permission.WRITE_CALENDAR";
const static char PERMISSION_NAME_527[] = "ohos.permission.WRITE_CALL_LOG";
const static char PERMISSION_NAME_528[] = "ohos.permission.WRITE_CONTACTS";
const static char PERMISSION_NAME_529[] = "ohos.permission.READ_MESSAGES";
const static char PERMISSION_NAME_530[] = "ohos.permission.READ_CELL_MESSAGES";
const static char PERMISSION_NAME_531[] = "ohos.permission.READ_CONTACTS";
const static char PERMISSION_NAME_532[] = "ohos.permission.READ_CALL_LOG";
const static char PERMISSION_NAME_533[] = "ohos.permission.CHECK_CALL_LOG";
const static char PERMISSION_NAME_534[] = "ohos.permission.READ_CALENDAR";
const static char PERMISSION_NAME_535[] = "ohos.permission.ANSWER_CALL";
const static char PERMISSION_NAME_536[] = "ohos.permission.APPROXIMATELY_LOCATION";
const static char PERMISSION_NAME_537[] = "ohos.permission.CAMERA";
const static char PERMISSION_NAME_538[] = "ohos.permission.READ_IMAGEVIDEO";
const static char PERMISSION_NAME_539[] = "ohos.permission.WRITE_IMAGEVIDEO";
const static char PERMISSION_NAME_540[] = "ohos.permission.WRITE_AUDIO";
const static char PERMISSION_NAME_541[] = "ohos.permission.WRITE_DOCUMENT";
const static char PERMISSION_NAME_542[] = "ohos.permission.READ_WHOLE_CALENDAR";
const static char PERMISSION_NAME_543[] = "ohos.permission.WRITE_WHOLE_CALENDAR";
const static char PERMISSION_NAME_544[] = "ohos.permission.APP_TRACKING_CONSENT";
const static char PERMISSION_NAME_545[] = "ohos.permission.READ_AUDIO";
const static char PERMISSION_NAME_546[] = "ohos.permission.READ_DOCUMENT";
const static char PERMISSION_NAME_547[] = "ohos.permission.ACCESS_BLUETOOTH";
const static char PERMISSION_NAME_548[] = "ohos.permission.GET_INSTALLED_BUNDLE_LIST";
const static char PERMISSION_NAME_549[] = "ohos.permission.READ_PASTEBOARD";
const static char PERMISSION_NAME_550[] = "ohos.permission.READ_WRITE_DOWNLOAD_DIRECTORY";
const static char PERMISSION_NAME_551[] = "ohos.permission.READ_WRITE_DOCUMENTS_DIRECTORY";
const static char PERMISSION_NAME_552[] = "ohos.permission.READ_WRITE_DESKTOP_DIRECTORY";
const static char PERMISSION_NAME_553[] = "ohos.permission.ACCESS_NEARLINK";
const static char PERMISSION_NAME_554[] = "ohos.permission.PRELOAD_APPLICATION";
const static char PERMISSION_NAME_555[] = "ohos.permission.MANAGE_INPUT_INFRARED_EMITTER";
const static char PERMISSION_NAME_556[] = "ohos.permission.PRELOAD_UI_EXTENSION_ABILITY";
const static char PERMISSION_NAME_557[] = "ohos.permission.ACCESS_LOCAL_BACKUP";
const static char PERMISSION_NAME_558[] = "ohos.permission.ACCESS_SYSTEM_APP_CERT";
const static char PERMISSION_NAME_559[] = "ohos.permission.ACCESS_USER_TRUSTED_CERT";
const static char PERMISSION_NAME_560[] = "ohos.permission.ACCESS_BOOSTER_SERVICE";
const static char PERMISSION_NAME_561[] = "ohos.permission.CAST_AUDIO_OUTPUT";
const static char PERMISSION_NAME_562[] = "ohos.permission.KILL_APP_PROCESSES";
const static char PERMISSION_NAME_563[] = "ohos.permission.cli.START_ABILITY";
const static char PERMISSION_NAME_564[] = "ohos.permission.cli.KILL_APP_PROCESSES";
const static char PERMISSION_NAME_565[] = "ohos.permission.WRITE_RINGTONE";
const static char PERMISSION_NAME_566[] = "ohos.permission.UPDATE_QUICKFIX";
const static char PERMISSION_NAME_567[] = "ohos.permission.GET_QUICKFIX_INFO";
const static char PERMISSION_NAME_568[] = "ohos.permission.CHECK_QUICKFIX_RESULT";
const static char PERMISSION_NAME_569[] = "ohos.permission.ACCESS_SCREEN_LOCK_MEDIA_DATA";
const static char PERMISSION_NAME_570[] = "ohos.permission.ACCESS_SCREEN_LOCK_ALL_DATA";
const static char PERMISSION_NAME_571[] = "ohos.permission.PROTECT_SCREEN_LOCK_DATA";
const static char PERMISSION_NAME_572[] = "ohos.permission.MANAGE_SETTINGS";
const static char PERMISSION_NAME_573[] = "ohos.permission.ACCESS_DEVICE_COLLABORATION_PRIVATE_ABILITY";
const static char PERMISSION_NAME_574[] = "ohos.permission.ACCESS_DEVICE_COLLABORATION_SERVICE";
const static char PERMISSION_NAME_575[] = "ohos.permission.ACCESS_FUSION_AWARENESS_DATA";
const static char PERMISSION_NAME_576[] = "ohos.permission.ACCESS_RINGTONE_RESOURCE";
const static char PERMISSION_NAME_577[] = "ohos.permission.ACCESS_FILE_CONTENT_SHARE";
const static char PERMISSION_NAME_578[] = "ohos.permission.MANAGE_FINDNETWORK";
const static char PERMISSION_NAME_579[] = "ohos.permission.OPERATE_FINDNETWORK";
const static char PERMISSION_NAME_580[] = "ohos.permission.QUERY_FINDNETWORK_LOCATION";
const static char PERMISSION_NAME_581[] = "ohos.permission.REGISTER_FINDNETWORK_ACCESSORY";
const static char PERMISSION_NAME_582[] = "ohos.permission.EXPORT_FINDNETWORK_KEY";
const static char PERMISSION_NAME_583[] = "ohos.permission.MANAGE_SHUTDOWN_FINDNETWORK";
const static char PERMISSION_NAME_584[] = "ohos.permission.MANAGE_SOFTBUS_NETWORK";
const static char PERMISSION_NAME_585[] = "ohos.permission.ALLOW_TIPS_ACCESS";
const static char PERMISSION_NAME_586[] = "ohos.permission.SET_FOREGROUND_HAP_REMINDER";
const static char PERMISSION_NAME_587[] = "ohos.permission.INJECT_INPUT_EVENT";
const static char PERMISSION_NAME_588[] = "ohos.permission.ACCESS_SUBSCRIPTION_CAPSULE_DATA";
const static char PERMISSION_NAME_589[] = "ohos.permission.PRE_START_ATOMIC_SERVICE";
const static char PERMISSION_NAME_590[] = "ohos.permission.QUERY_SECURITY_EVENT";
const static char PERMISSION_NAME_591[] = "ohos.permission.REPORT_SECURITY_EVENT";
const static char PERMISSION_NAME_592[] = "ohos.permission.QUERY_SECURITY_MODEL_RESULT";
const static char PERMISSION_NAME_593[] = "ohos.permission.MANAGE_SECURITY_GUARD_CONFIG";
const static char PERMISSION_NAME_594[] = "ohos.permission.COLLECT_SECURITY_EVENT";
const static char PERMISSION_NAME_595[] = "ohos.permission.QUERY_AUDIT_EVENT";
const static char PERMISSION_NAME_596[] = "ohos.permission.QUERY_SECURITY_POLICY_FROM_CLOUD";
const static char PERMISSION_NAME_597[] = "ohos.permission.REPORT_SECURITY_EVENT_TO_CLOUD";
const static char PERMISSION_NAME_598[] = "ohos.permission.ACCESS_FACTORY_OTA_DIR";
const static char PERMISSION_NAME_599[] = "ohos.permission.FILTER_INPUT_EVENT";
const static char PERMISSION_NAME_600[] = "ohos.permission.MANAGE_MOUSE_CURSOR";
const static char PERMISSION_NAME_601[] = "ohos.permission.INPUT_DEVICE_CONTROLLER";
const static char PERMISSION_NAME_602[] = "ohos.permission.INPUT_PANEL_STATUS_PUBLISHER";
const static char PERMISSION_NAME_603[] = "ohos.permission.DUMP_AUDIO";
const static char PERMISSION_NAME_604[] = "ohos.permission.ACTIVATE_DEVICE_PSI";
const static char PERMISSION_NAME_605[] = "ohos.permission.GET_ALL_PROCESSES";
const static char PERMISSION_NAME_606[] = "ohos.permission.OPEN_FILE";
const static char PERMISSION_NAME_607[] = "ohos.permission.PROCESS_FILE_COPY_PASTE";
const static char PERMISSION_NAME_608[] = "ohos.permission.CLEAR_RECYCLEBIN";
const static char PERMISSION_NAME_609[] = "ohos.permission.GET_FILE_THUMBNAIL";
const static char PERMISSION_NAME_610[] = "ohos.permission.PUBLISH_DISPLAY_ROTATION_EVENT";
const static char PERMISSION_NAME_611[] = "ohos.permission.PUBLISH_CAST_PLUGGED_EVENT";
const static char PERMISSION_NAME_612[] = "ohos.permission.NETWORK_DHCP";
const static char PERMISSION_NAME_613[] = "ohos.permission.ACCESS_CAR_DISTRIBUTED_ENGINE";
const static char PERMISSION_NAME_614[] = "ohos.permission.ALLOW_CONNECT_CAR";
const static char PERMISSION_NAME_615[] = "ohos.permission.MANAGE_NET_FIREWALL";
const static char PERMISSION_NAME_616[] = "ohos.permission.GET_NET_FIREWALL";
const static char PERMISSION_NAME_617[] = "ohos.permission.ACCESS_IDM_WIDGET";
const static char PERMISSION_NAME_618[] = "ohos.permission.MANAGE_ACCESSORY";
const static char PERMISSION_NAME_619[] = "ohos.permission.COLLECT_ACCESSORY_LOG";
const static char PERMISSION_NAME_620[] = "ohos.permission.ACCESS_DISTRIBUTED_MODEM";
const static char PERMISSION_NAME_621[] = "ohos.permission.GET_ETHERNET_LOCAL_MAC";
const static char PERMISSION_NAME_622[] = "ohos.permission.ALLOW_SHOW_NON_SECURE_WINDOWS";
const static char PERMISSION_NAME_623[] = "ohos.permission.GRANT_SHORT_TERM_WRITE_MEDIAVIDEO";
const static char PERMISSION_NAME_624[] = "ohos.permission.SHORT_TERM_WRITE_IMAGEVIDEO";
const static char PERMISSION_NAME_625[] = "ohos.permission.CONNECT_PUSH_EXTENSION";
const static char PERMISSION_NAME_626[] = "ohos.permission.CONNECT_VOIP_EXTENSION";
const static char PERMISSION_NAME_627[] = "ohos.permission.CALLED_TRANSITION_ON_LOCK_SCREEN";
const static char PERMISSION_NAME_628[] = "ohos.permission.CALLED_BELOW_LOCK_SCREEN";
const static char PERMISSION_NAME_629[] = "ohos.permission.SUPERVISE_KIA_SERVICE";
const static char PERMISSION_NAME_630[] = "ohos.permission.WINDOW_TOPMOST";
const static char PERMISSION_NAME_631[] = "ohos.permission.BLOCK_ALL_APP_START";
const static char PERMISSION_NAME_632[] = "ohos.permission.START_UIABILITY_TO_HIDDEN";
const static char PERMISSION_NAME_633[] = "ohos.permission.ACCESS_SUPER_HUB";
const static char PERMISSION_NAME_634[] = "ohos.permission.READ_WRITE_USB_DEV";
const static char PERMISSION_NAME_635[] = "ohos.permission.READ_WRITE_USER_FILE";
const static char PERMISSION_NAME_636[] = "ohos.permission.USER_AUTH_FROM_BACKGROUND";
const static char PERMISSION_NAME_637[] = "ohos.permission.READ_WEATHER_DATA";
const static char PERMISSION_NAME_638[] = "ohos.permission.MANAGE_APP_KEEP_ALIVE";
const static char PERMISSION_NAME_639[] = "ohos.permission.MANAGE_APP_KEEP_ALIVE_INTERNAL";
const static char PERMISSION_NAME_640[] = "ohos.permission.CALLED_UIEXTENSION_ON_LOCK_SCREEN";
const static char PERMISSION_NAME_641[] = "ohos.permission.READ_APP_LOCK";
const static char PERMISSION_NAME_642[] = "ohos.permission.WRITE_APP_LOCK";
const static char PERMISSION_NAME_643[] = "ohos.permission.ACCESS_APP_LOCK";
const static char PERMISSION_NAME_644[] = "ohos.permission.ACCESS_CAR_CONTROL";
const static char PERMISSION_NAME_645[] = "ohos.permission.ACCESS_APP_SINGLE_PERMISSION_MANAGEMENT";
const static char PERMISSION_NAME_646[] = "ohos.permission.MANAGE_APN_SETTING";
const static char PERMISSION_NAME_647[] = "ohos.permission.ACCESS_NET_TRACE_INFO";
const static char PERMISSION_NAME_648[] = "ohos.permission.LINKTURBO";
const static char PERMISSION_NAME_649[] = "ohos.permission.kernel.DISABLE_CODE_MEMORY_PROTECTION";
const static char PERMISSION_NAME_650[] = "ohos.permission.kernel.ALLOW_WRITABLE_CODE_MEMORY";
const static char PERMISSION_NAME_651[] = "ohos.permission.CAPTURE_PLAYBACK";
const static char PERMISSION_NAME_652[] = "ohos.permission.MICROPHONE_BACKGROUND";
const static char PERMISSION_NAME_653[] = "ohos.permission.ENABLE_EXPERIENCE_HBM";
const static char PERMISSION_NAME_654[] = "ohos.permission.USE_USER_ACCESS_MANAGER";
const static char PERMISSION_NAME_655[] = "ohos.permission.ACCESS_ENTERPRISE_USER_TRUSTED_CERT";
const static char PERMISSION_NAME_656[] = "ohos.permission.kernel.ALLOW_EXECUTABLE_FORT_MEMORY";
const static char PERMISSION_NAME_657[] = "ohos.permission.ACCESS_ACCOUNT_SERVICE_EXTENSION_ABILITY";
const static char PERMISSION_NAME_658[] = "ohos.permission.NDK_START_SELF_UI_ABILITY";
const static char PERMISSION_NAME_659[] = "ohos.permission.kernel.ALLOW_USE_JITFORT_INTERFACE";
const static char PERMISSION_NAME_660[] = "ohos.permission.kernel.DISABLE_GOTPLT_RO_PROTECTION";
const static char PERMISSION_NAME_661[] = "ohos.permission.SET_LAUNCH_REASON_MESSAGE";
const static char PERMISSION_NAME_662[] = "ohos.permission.ALLOW_ACCESS_TIPS";
const static char PERMISSION_NAME_663[] = "ohos.permission.GET_DOMAIN_ACCOUNT_SERVER_CONFIGS";
const static char PERMISSION_NAME_664[] = "ohos.permission.MANAGE_DOMAIN_ACCOUNT_SERVER_CONFIGS";
const static char PERMISSION_NAME_665[] = "ohos.permission.MANAGE_DOMAIN_ACCOUNTS";
const static char PERMISSION_NAME_666[] = "ohos.permission.ANTI_FRAUD";
const static char PERMISSION_NAME_667[] = "ohos.permission.LOCATION_SWITCH_IGNORED";
const static char PERMISSION_NAME_668[] = "ohos.permission.SET_MUTE_POLICY";
const static char PERMISSION_NAME_669[] = "ohos.permission.GET_ANIM_POLICY";
const static char PERMISSION_NAME_670[] = "ohos.permission.ACCESS_DLP_HIDE_INFO";
const static char PERMISSION_NAME_671[] = "ohos.permission.DLP_GET_HIDE_STATUS";
const static char PERMISSION_NAME_672[] = "ohos.permission.GET_SIGNATURE_INFO";
const static char PERMISSION_NAME_673[] = "ohos.permission.SET_PAC_URL";
const static char PERMISSION_NAME_674[] = "ohos.permission.ACCESS_DISK_PHY_INFO";
const static char PERMISSION_NAME_675[] = "ohos.permission.MANAGE_EDM_POLICY";
const static char PERMISSION_NAME_676[] = "ohos.permission.ACCESS_USER_ACCOUNT_INFO";
const static char PERMISSION_NAME_677[] = "ohos.permission.ACCESS_CUSTOM_RINGTONE";
const static char PERMISSION_NAME_678[] = "ohos.permission.PERFORM_LOCAL_DEBUG";
const static char PERMISSION_NAME_679[] = "ohos.permission.ACCESS_STARTUPGUIDE";
const static char PERMISSION_NAME_680[] = "ohos.permission.ANTIFRAUD_DETECT";
const static char PERMISSION_NAME_681[] = "ohos.permission.ANTIFRAUD_PICTURE_DETECT";
const static char PERMISSION_NAME_682[] = "ohos.permission.ANTIFRAUD_MODEL_DOWNLOAD";
const static char PERMISSION_NAME_683[] = "ohos.permission.ANTIFRAUD_VOICE_DETECT";
const static char PERMISSION_NAME_684[] = "ohos.permission.ACCESS_APP_CLONE_DIR";
const static char PERMISSION_NAME_685[] = "ohos.permission.ACCESS_MEDIALIB_RESTORE";
const static char PERMISSION_NAME_686[] = "ohos.permission.UPDATE_FONT";
const static char PERMISSION_NAME_687[] = "ohos.permission.VISIBLE_WINDOW_INFO";
const static char PERMISSION_NAME_688[] = "ohos.permission.READ_DLP_HIDE_SWITCH";
const static char PERMISSION_NAME_689[] = "ohos.permission.WRITE_DLP_HIDE_SWITCH";
const static char PERMISSION_NAME_690[] = "ohos.permission.GET_EDM_CONFIG";
const static char PERMISSION_NAME_691[] = "ohos.permission.UNLOCK_DEVELOPER_MODE";
const static char PERMISSION_NAME_692[] = "ohos.permission.CONNECT_DISTRIBUTED_EXTENSION";
const static char PERMISSION_NAME_693[] = "ohos.permission.SET_NET_EXT_ATTRIBUTE";
const static char PERMISSION_NAME_694[] = "ohos.permission.ENTERPRISE_ACCESS_DLP_FILE";
const static char PERMISSION_NAME_695[] = "ohos.permission.GET_FILE_ICON";
const static char PERMISSION_NAME_696[] = "ohos.permission.PARENT_CONTROL_UI";
const static char PERMISSION_NAME_697[] = "ohos.permission.PARENT_CONTROL_SERVICE";
const static char PERMISSION_NAME_698[] = "ohos.permission.MINORS_PROTECTION_UI";
const static char PERMISSION_NAME_699[] = "ohos.permission.ACCESS_CALENDARDATA_FOR_BROKER";
const static char PERMISSION_NAME_700[] = "ohos.permission.READ_DHA";
const static char PERMISSION_NAME_701[] = "ohos.permission.WRITE_DHA";
const static char PERMISSION_NAME_702[] = "ohos.permission.NOTIFY_DHA";
const static char PERMISSION_NAME_703[] = "ohos.permission.CUSTOMIZE_SAVE_BUTTON";
const static char PERMISSION_NAME_704[] = "ohos.permission.SEND_NOTIFICATION_CROSS_USER";
const static char PERMISSION_NAME_705[] = "ohos.permission.HIVIEW_TRACE_MANAGE";
const static char PERMISSION_NAME_706[] = "ohos.permission.SANDBOX_ACCESS_MANAGER";
const static char PERMISSION_NAME_707[] = "ohos.permission.BACKGROUND_MANAGER_POWER_SAVE_MODE";
const static char PERMISSION_NAME_708[] = "ohos.permission.ACCESSIBILITY_EXTENSION_ABILITY";
const static char PERMISSION_NAME_709[] = "ohos.permission.RESTORE_APP";
const static char PERMISSION_NAME_710[] = "ohos.permission.READ_PARENT_CONTROL_DATA";
const static char PERMISSION_NAME_711[] = "ohos.permission.WRITE_PARENT_CONTROL_DATA";
const static char PERMISSION_NAME_712[] = "ohos.permission.NETWORK_SIMULATE";
const static char PERMISSION_NAME_713[] = "ohos.permission.ALLOW_IOURING";
const static char PERMISSION_NAME_714[] = "ohos.permission.GET_ABILITY_INFO";
const static char PERMISSION_NAME_715[] = "ohos.permission.kernel.AUTH_AUDIT_EVENT";
const static char PERMISSION_NAME_716[] = "ohos.permission.kernel.ALLOW_APP_CODE_DECRYPT";
const static char PERMISSION_NAME_717[] = "ohos.permission.SUPPORT_APP_SERVICE_EXTENSION";
const static char PERMISSION_NAME_718[] = "ohos.permission.GET_ENTERPRISE_CONFIG";
const static char PERMISSION_NAME_719[] = "ohos.permission.SUPPORT_INSTALL_ON_U1";
const static char PERMISSION_NAME_720[] = "ohos.permission.GRANT_URI_PERMISSION_AS_CALLER";
const static char PERMISSION_NAME_721[] = "ohos.permission.ACCESS_FIDO2_ONLINEAUTH";
const static char PERMISSION_NAME_722[] = "ohos.permission.ACCESS_FIDO2_ONLINEAUTH_PRIVILEGE";
const static char PERMISSION_NAME_723[] = "ohos.permission.PUBLISH_FORM_CROSS_BUNDLE";
const static char PERMISSION_NAME_724[] = "ohos.permission.VIRUS_PROTECTION_SERVICE";
const static char PERMISSION_NAME_725[] = "ohos.permission.UPLOAD_SAMPLE_FILE";
const static char PERMISSION_NAME_726[] = "ohos.permission.DOWNLOAD_POLICY_FILE";
const static char PERMISSION_NAME_727[] = "ohos.permission.NOTIFY_VIRUS_PROTECTION";
const static char PERMISSION_NAME_728[] = "ohos.permission.CONTINUATION_NOTIFY";
const static char PERMISSION_NAME_729[] = "ohos.permission.MANAGE_ANTIVIRUS";
const static char PERMISSION_NAME_730[] = "ohos.permission.REGISTER_ANTIVIRUS";
const static char PERMISSION_NAME_731[] = "ohos.permission.MANAGE_PREINSTALLED_ANTIVIRUS";
const static char PERMISSION_NAME_732[] = "ohos.permission.ACCESS_VIRUS_PROTECTION";
const static char PERMISSION_NAME_733[] = "ohos.permission.ENTERPRISE_MANAGE_EAP";
const static char PERMISSION_NAME_734[] = "ohos.permission.DETECT_GESTURE";
const static char PERMISSION_NAME_735[] = "ohos.permission.USE_FLOAT_BALL";
const static char PERMISSION_NAME_736[] = "ohos.permission.AUTO_RESTORE_MAIN_WINDOW";
const static char PERMISSION_NAME_737[] = "ohos.permission.FLOAT_VIEW";
const static char PERMISSION_NAME_738[] = "ohos.permission.READ_ALL_PHOTO";
const static char PERMISSION_NAME_739[] = "ohos.permission.WRITE_ALL_PHOTO";
const static char PERMISSION_NAME_740[] = "ohos.permission.ACCESS_TVCOOPERATION";
const static char PERMISSION_NAME_741[] = "ohos.permission.THEME_SKIN";
const static char PERMISSION_NAME_742[] = "ohos.permission.FILE_ACCESS_FOR_PRIVATE_SPACE";
const static char PERMISSION_NAME_743[] = "ohos.permission.ACCESS_DFX_LOG_DIR";
const static char PERMISSION_NAME_744[] = "ohos.permission.CLOUD_ROM_UPDATE";
const static char PERMISSION_NAME_745[] = "ohos.permission.MOUNT_HDCDEBUG_PATH";
const static char PERMISSION_NAME_746[] = "ohos.permission.ACCESS_CAMERA_SCENARIOS_CARD";
const static char PERMISSION_NAME_747[] = "ohos.permission.CONNECT_SELECTION_EXTENSION";
const static char PERMISSION_NAME_748[] = "ohos.permission.CALL_TPM_CMD";
const static char PERMISSION_NAME_749[] = "ohos.permission.atomicService.MANAGE_STORAGE";
const static char PERMISSION_NAME_750[] = "ohos.permission.TRIGGER_LOCAL_WANTAGENT";
const static char PERMISSION_NAME_751[] = "ohos.permission.kernel.NET_RAW";
const static char PERMISSION_NAME_752[] = "ohos.permission.kernel.DEBUGGER";
const static char PERMISSION_NAME_753[] = "ohos.permission.kernel.ALLOW_DEBUG";
const static char PERMISSION_NAME_754[] = "ohos.permission.READ_LOCAL_DEVICE_NAME";
const static char PERMISSION_NAME_755[] = "ohos.permission.SET_WINDOW_TRANSPARENT";
const static char PERMISSION_NAME_756[] = "ohos.permission.kernel.IGNORE_LIBRARY_VALIDATION";
const static char PERMISSION_NAME_757[] = "ohos.permission.kernel.LOAD_INDEPENDENT_LIBRARY";
const static char PERMISSION_NAME_758[] = "ohos.permission.ENTERPRISE_MANAGE_USER_GRANT_PERMISSION";
const static char PERMISSION_NAME_759[] = "ohos.permission.kernel.CODE_PROTECT_MANAGE";
const static char PERMISSION_NAME_760[] = "ohos.permission.GET_SCREEN_CONTENT";
const static char PERMISSION_NAME_761[] = "ohos.permission.ACCESS_DISTRIBUTED_KEY_STORE";
const static char PERMISSION_NAME_762[] = "ohos.permission.SIMULATE_USER_INPUT";
const static char PERMISSION_NAME_763[] = "ohos.permission.KEEP_BACKGROUND_RUNNING_SYSTEM";
const static char PERMISSION_NAME_764[] = "ohos.permission.GET_BACKGROUND_TASK_INFO";
const static char PERMISSION_NAME_765[] = "ohos.permission.SET_BACKGROUND_TASK_STATE";
const static char PERMISSION_NAME_766[] = "ohos.permission.SANDBOX_ACCESS_MANAGER_EXT";
const static char PERMISSION_NAME_767[] = "ohos.permission.ACCESS_MAPDATA_DIR";
const static char PERMISSION_NAME_768[] = "ohos.permission.CONNECT_MECHANIC_HARDWARE";
const static char PERMISSION_NAME_769[] = "ohos.permission.kernel.READ_PROTECT_RANGE";
const static char PERMISSION_NAME_770[] = "ohos.permission.REPORT_POWER_SCENE_EVENT";
const static char PERMISSION_NAME_771[] = "ohos.permission.ENTERPRISE_WORKSPACES_EVENT_SUBSCRIBE";
const static char PERMISSION_NAME_772[] = "ohos.permission.MEMOSPACE_SYNC";
const static char PERMISSION_NAME_773[] = "ohos.permission.GET_P2P_CONNECTION_INFO";
const static char PERMISSION_NAME_774[] = "ohos.permission.READ_IOT_DEVICE_BASIC_DATA";
const static char PERMISSION_NAME_775[] = "ohos.permission.READ_IOT_DEVICE_PRIVATE_DATA";
const static char PERMISSION_NAME_776[] = "ohos.permission.GET_DEVICE_INDEPENDENT_BINARY_CERT";
const static char PERMISSION_NAME_777[] = "ohos.permission.SET_DEVICE_INDEPENDENT_BINARY_CERT_STATUS";
const static char PERMISSION_NAME_778[] = "ohos.permission.ACCESS_PICKER_SHIELD_ANIMATE";
const static char PERMISSION_NAME_779[] = "ohos.permission.ENTERPRISE_DATA_IDENTIFY_FILE";
const static char PERMISSION_NAME_780[] = "ohos.permission.ENTERPRISE_MANAGE_DEVICE_ADMIN";
const static char PERMISSION_NAME_781[] = "ohos.permission.ENTERPRISE_READ_LOG";
const static char PERMISSION_NAME_782[] = "ohos.permission.ENTERPRISE_START_ABILITIES";
const static char PERMISSION_NAME_783[] = "ohos.permission.ENTERPRISE_DEACTIVATE_DEVICE_ADMIN";
const static char PERMISSION_NAME_784[] = "ohos.permission.ENTERPRISE_REQUEST_PUBLISH_FORM";
const static char PERMISSION_NAME_785[] = "ohos.permission.GET_NPU_LARGEMEM_PRIVILEGED";
const static char PERMISSION_NAME_786[] = "ohos.permission.START_WINDOW_BELOW_LOCK_SCREEN";
const static char PERMISSION_NAME_787[] = "ohos.permission.SET_SYSTEMSHARE_APPLAUNCHTRUSTLIST";
const static char PERMISSION_NAME_788[] = "ohos.permission.HOOK_KEY_EVENT";
const static char PERMISSION_NAME_789[] = "ohos.permission.READ_DIAGNOSTIC_LOGS";
const static char PERMISSION_NAME_790[] = "ohos.permission.CAPTURE_SCREEN_ALL";
const static char PERMISSION_NAME_791[] = "ohos.permission.INJECT_PLAYBACK_TO_AUDIO_CAPTURE";
const static char PERMISSION_NAME_792[] = "ohos.permission.CONNECT_FAULT_LOG_EXTENSION";
const static char PERMISSION_NAME_793[] = "ohos.permission.TIMEOUT_SCREENOFF_DISABLE_LOCK";
const static char PERMISSION_NAME_794[] = "ohos.permission.CUSTOM_SCREEN_RECORDING";
const static char PERMISSION_NAME_795[] = "ohos.permission.ACCESS_USER_FULL_DISK";
const static char PERMISSION_NAME_796[] = "ohos.permission.WEB_NATIVE_MESSAGING";
const static char PERMISSION_NAME_797[] = "ohos.permission.ACCESS_CLOUD_DISK_INFO";
const static char PERMISSION_NAME_798[] = "ohos.permission.MANAGE_SELF_SKILLS";
const static char PERMISSION_NAME_799[] = "ohos.permission.DATA_IDENTIFY_ANONYMIZE";
const static char PERMISSION_NAME_800[] = "ohos.permission.GET_PERMISSION_POLICY";
const static char PERMISSION_NAME_801[] = "ohos.permission.ACCESS_XR_GLASSES";
const static char PERMISSION_NAME_802[] = "ohos.permission.LOCK_WINDOW_CURSOR";
const static char PERMISSION_NAME_803[] = "ohos.permission.SUBSCRIBE_NOTIFICATION";
const static char PERMISSION_NAME_804[] = "ohos.permission.MANAGE_DYNAMIC_UTD_TYPE";
const static char PERMISSION_NAME_805[] = "ohos.permission.ALLOW_EXTERNAL_NATIVE_CODE";
const static char PERMISSION_NAME_806[] = "ohos.permission.vehicle.VEHICLE_CDM_READ";
const static char PERMISSION_NAME_807[] = "ohos.permission.vehicle.VEHICLE_CDM_WRITE";
const static char PERMISSION_NAME_808[] = "ohos.permission.GET_IP_MAC_INFO";
const static char PERMISSION_NAME_809[] = "ohos.permission.kernel.EXEMPT_ANONYMOUS_EXECUTABLE_MEMORY";
const static char PERMISSION_NAME_810[] = "ohos.permission.INHERIT_PARENT_PERMISSION";
const static char PERMISSION_NAME_811[] = "ohos.permission.DATACLONE_ACCESS_FILE_MANAGER";
const static char PERMISSION_NAME_812[] = "ohos.permission.atomicService.MANAGE_AGING";
const static char PERMISSION_NAME_813[] = "ohos.permission.CUSTOMIZE_MENU_ICON";
const static char PERMISSION_NAME_814[] = "ohos.permission.ALLOW_COREDUMP";
const static char PERMISSION_NAME_815[] = "ohos.permission.MANAGE_MEDIA_RESOURCES_FOR_PUBLIC";
const static char PERMISSION_NAME_816[] = "ohos.permission.PUBLISH_FORM_CROSS_BUNDLE_CONTROL";
const static char PERMISSION_NAME_817[] = "ohos.permission.ACCESS_ANCO_APP_DATA";
const static char PERMISSION_NAME_818[] = "ohos.permission.GET_DONOTDISTURB_STATE";
const static char PERMISSION_NAME_819[] = "ohos.permission.MANAGE_BLUETOOTH_ADVERTISER_NAME";
const static char PERMISSION_NAME_820[] = "ohos.permission.MANAGE_MEDIA_SHARED_RESOURCE";
const static char PERMISSION_NAME_821[] = "ohos.permission.MANAGE_CLOUD_DATA_SERVICE";
const static char PERMISSION_NAME_822[] = "ohos.permission.MANAGE_RISK_PHOTOS";
const static char PERMISSION_NAME_823[] = "ohos.permission.READ_CLOUD_IMAGEVIDEO";
const static char PERMISSION_NAME_824[] = "ohos.permission.MANAGE_CALL_FOR_DEVICES";
const static char PERMISSION_NAME_825[] = "ohos.permission.CONNECT_PARTNER_EXTENSION";
const static char PERMISSION_NAME_826[] = "ohos.permission.ACCESS_SECURE_FENCE";
const static char PERMISSION_NAME_827[] = "ohos.permission.ACCESS_MINI_SYSTEM";
const static char PERMISSION_NAME_828[] = "ohos.permission.MANAGE_USER_POLICY";
const static char PERMISSION_NAME_829[] = "ohos.permission.REMOVE_PERMISSION_USED_RECORD";
const static char PERMISSION_NAME_830[] = "ohos.permission.QUERY_TOOL_PERMISSIONS";
const static char PERMISSION_NAME_831[] = "ohos.permission.MANAGE_TOOL_RUNTIME_PERMISSIONS";
const static char PERMISSION_NAME_832[] = "ohos.permission.MANAGE_TOOL_TOKENID";
const static char PERMISSION_NAME_833[] = "ohos.permission.MANAGE_STANDBY";
const static char PERMISSION_NAME_834[] = "ohos.permission.ACCESS_STANDBY";
const static char PERMISSION_NAME_835[] = "ohos.permission.vehicle.CAR_MODE_MANAGEMENT";
const static char PERMISSION_NAME_836[] = "ohos.permission.vehicle.ACCESS_DFT_LOG";
const static char PERMISSION_NAME_837[] = "ohos.permission.vehicle.AUTO_UPDATER";
const static char PERMISSION_NAME_838[] = "ohos.permission.vehicle.CAR_LOG_SERVICE";
const static char PERMISSION_NAME_839[] = "ohos.permission.ACCESS_CAR_AUDIO";
const static char PERMISSION_NAME_840[] = "ohos.permission.vehicle.TBOX_CELLULAR_INFO";
const static char PERMISSION_NAME_841[] = "ohos.permission.vehicle.MANAGE_TBOX_CELLULAR";
const static char PERMISSION_NAME_842[] = "ohos.permission.vehicle.TBOX_WIFI_INFO";
const static char PERMISSION_NAME_843[] = "ohos.permission.vehicle.MANAGE_TBOX_WIFI";
const static char PERMISSION_NAME_844[] = "ohos.permission.vehicle.PACKET_CAPTURE_INFO";
const static char PERMISSION_NAME_845[] = "ohos.permission.vehicle.CCN_SELF_HEALING";
const static char PERMISSION_NAME_846[] = "ohos.permission.ACQUIRE_LOCAL_ACCOUNT_AUTHORIZATION";
const static char PERMISSION_NAME_847[] = "ohos.permission.GET_LOCAL_ACCOUNT_IDENTIFIERS";
const static char PERMISSION_NAME_848[] = "ohos.permission.DLP_POLICY_MANAGER";
const static char PERMISSION_NAME_849[] = "ohos.permission.SCAN_REMEDIATE_VIRUS";
const static char PERMISSION_NAME_850[] = "ohos.permission.ASSET_CACHE_MANAGER";
const static char PERMISSION_NAME_851[] = "ohos.permission.GET_AGENT_CARD";
const static char PERMISSION_NAME_852[] = "ohos.permission.CONNECT_OBJECTEDITOR_EXTENSION";
const static char PERMISSION_NAME_853[] = "ohos.permission.KEEP_BACKGROUND_RUNNING_SPECIAL_SCENARIO";
const static char PERMISSION_NAME_854[] = "ohos.permission.REGISTER_OBJECTEDITOR_EXTENSION";
const static char PERMISSION_NAME_855[] = "ohos.permission.CONNECT_AGENT";
const static char PERMISSION_NAME_856[] = "ohos.permission.REVOKE_FILE_ACCESS_PERSIST";
const static char PERMISSION_NAME_857[] = "ohos.permission.ACCESS_SHARED_FILE";
const static char PERMISSION_NAME_858[] = "ohos.permission.GET_FILE_ACCESS_PERSIST";
const static char PERMISSION_NAME_859[] = "ohos.permission.HDR_BRIGHTNESS";
const static char PERMISSION_NAME_860[] = "ohos.permission.INPUT_DEVICE_CONFIGURATOR";
const static char PERMISSION_NAME_861[] = "ohos.permission.SET_WINDOW_TOUCH_AREAS";
const static char PERMISSION_NAME_862[] = "ohos.permission.READ_APP_PROTECTION_RECORD";
const static char PERMISSION_NAME_863[] = "ohos.permission.WRITE_APP_PROTECTION_RECORD";
const static char PERMISSION_NAME_864[] = "ohos.permission.GET_TICKET_INFO";
const static char PERMISSION_NAME_865[] = "ohos.permission.READ_SPAM_SHIELD_SETTING";
const static char PERMISSION_NAME_866[] = "ohos.permission.WRITE_SPAM_SHIELD_SETTING";
const static char PERMISSION_NAME_867[] = "ohos.permission.CONTROL_DEVICE";
const static char PERMISSION_NAME_868[] = "ohos.permission.ACCESS_DEVELOPER_PCAP_SWITCH";
const static char PERMISSION_NAME_869[] = "ohos.permission.CLI_MANAGE_WEB_SANDBOX";
const static char PERMISSION_NAME_870[] = "ohos.permission.QUERY_CLI_TOOL";
const static char PERMISSION_NAME_871[] = "ohos.permission.QUERY_PUBLIC_CLI_TOOL";
const static char PERMISSION_NAME_872[] = "ohos.permission.EXEC_CLI_TOOL";
const static char PERMISSION_NAME_873[] = "ohos.permission.EXEC_PUBLIC_CLI_TOOL";
const static char PERMISSION_NAME_874[] = "ohos.permission.REGISTER_CLI_TOOL";
const static char PERMISSION_NAME_875[] = "ohos.permission.MODIFY_AGENT_CARD";
const static char PERMISSION_NAME_876[] = "ohos.permission.ACCESS_FUNCTION";
const static char PERMISSION_NAME_877[] = "ohos.permission.START_ABILITY_TO_PAGE";
const static char PERMISSION_NAME_878[] = "ohos.permission.CROSS_OS_INTERCONNECT";
const static char PERMISSION_NAME_879[] = "ohos.permission.EXEMPT_MOTION_SENSORS_RESTRICTION";
const static char PERMISSION_NAME_880[] = "ohos.permission.POWER_CONFIG";
const static char PERMISSION_NAME_881[] = "ohos.permission.ENCRYPT_VOLUME_MANAGER";
const static char PERMISSION_NAME_882[] = "ohos.permission.ODD_MANAGER";
const static char PERMISSION_NAME_883[] = "ohos.permission.NOTIFICATION_SYSTEM_SUBSCRIBER";
const static char PERMISSION_NAME_884[] = "ohos.permission.ALLOW_ACCESSORY_ACCESS";
const static char PERMISSION_NAME_885[] = "ohos.permission.MANAGE_AOD";
const static char PERMISSION_NAME_886[] = "ohos.permission.DCAS_OTA_PERMISSION";
const static char PERMISSION_NAME_887[] = "ohos.permission.DCAS_RUN_MODEL";
const static char PERMISSION_NAME_888[] = "ohos.permission.EXECUTE_DISTRIBUTED_INTENT";
const static char PERMISSION_NAME_889[] = "ohos.permission.CAMERA_SHARED";
const static char PERMISSION_NAME_890[] = "ohos.permission.ENTERPRISE_GET_INSTALLED_BUNDLE_LIST";
const static char PERMISSION_NAME_891[] = "ohos.permission.GET_TRUSTED_BUNDLE_INFO";
const static char PERMISSION_NAME_892[] = "ohos.permission.ACCESS_SUPPORT_FEEDBACK";
const static char PERMISSION_NAME_893[] = "ohos.permission.ACCESS_SUPPORT_HELP";
const static char PERMISSION_NAME_894[] = "ohos.permission.GET_CALL_TRANSFER_INFO";
const static char PERMISSION_NAME_895[] = "ohos.permission.ACCESS_DIGITAL_IDENTITY_ABILITY";
const static char PERMISSION_NAME_896[] = "ohos.permission.MANAGE_VOLUME_CRYPT";
const static char PERMISSION_NAME_897[] = "ohos.permission.MANAGE_VOLUME_ENCRYPTION_POLICY";
const static char PERMISSION_NAME_898[] = "ohos.permission.SUPPORT_CROSS_APP_EMBED_FOR_OA";
const static char PERMISSION_NAME_899[] = "ohos.permission.QUERY_VOLUME_ENCRYPTION_STATUS";
const static char PERMISSION_NAME_900[] = "ohos.permission.kernel.LOAD_CERTSIGN_LIBRARY_FOR_WEB";
const static char PERMISSION_NAME_901[] = "ohos.permission.LOAD_NATIVE_LIBRARY";
const static char PERMISSION_NAME_902[] = "ohos.permission.SUBSCRIBE_OUTDOOR_EXPLORATION_SERVICE";
const static char PERMISSION_NAME_903[] = "ohos.permission.MANAGE_SKILL_PRIVILEGE";
const static char PERMISSION_NAME_904[] = "ohos.permission.MANAGE_SKILL";
const static char PERMISSION_NAME_905[] = "ohos.permission.ACCESS_DEVICE_INTERCONNECTIVITY";
const static char PERMISSION_NAME_906[] = "ohos.permission.KNOCK_COLLABORATION";
const static char PERMISSION_NAME_907[] = "ohos.permission.kernel.AS_LDK_DRIVER";
const static char PERMISSION_NAME_908[] = "ohos.permission.CONNECT_GAME_ACCELERATION";
const static char PERMISSION_NAME_909[] = "ohos.permission.ACCESS_INTIMATE_RELATION_INFO";
const static char PERMISSION_NAME_910[] = "ohos.permission.SUPPORT_NP_PLUGIN_FOR_WEB";
const static char PERMISSION_NAME_911[] = "ohos.permission.cli.BUNDLE_ACTIVE_INFO";
const static char PERMISSION_NAME_912[] = "ohos.permission.kernel.TRAFFIC_FILTER";
const static char PERMISSION_NAME_913[] = "ohos.permission.QUERY_SPACE_OPTIMIZATION";
const static char PERMISSION_NAME_914[] = "ohos.permission.TV_MANAGE_SOURCE";
const static char PERMISSION_NAME_915[] = "ohos.permission.TV_MANAGE_PICTURE_QUALITY";
const static char PERMISSION_NAME_916[] = "ohos.permission.TV_GET_AUDIO_DEVICE_INFO";
const static char PERMISSION_NAME_917[] = "ohos.permission.TV_SET_AUDIO_DEVICE_INFO";
const static char PERMISSION_NAME_918[] = "ohos.permission.TV_MANAGE_SOUND_EFFECT";
const static char PERMISSION_NAME_919[] = "ohos.permission.TV_MANAGE_AI_AQ";
const static char PERMISSION_NAME_920[] = "ohos.permission.TV_MANAGE_CEC";
const static char PERMISSION_NAME_921[] = "ohos.permission.TV_CAMERA_AI";
const static char PERMISSION_NAME_922[] = "ohos.permission.TV_DIAGNOSIS";
const static char PERMISSION_NAME_923[] = "ohos.permission.TV_ACCESS_PROJECTION";
const static char PERMISSION_NAME_924[] = "ohos.permission.TV_MANAGE_LOGSYNC";
const static char PERMISSION_NAME_925[] = "ohos.permission.ENTERPRISE_VPN";
const static char PERMISSION_NAME_926[] = "ohos.permission.TV_ACCESSORY_MANAGE";
const static char PERMISSION_NAME_927[] = "ohos.permission.MANAGE_AUDIO_ACCESSORY";
const static char PERMISSION_NAME_928[] = "ohos.permission.automotive.SET_ADAS_CMD";
const static char PERMISSION_NAME_929[] = "ohos.permission.automotive.GET_ADAS_INFO";
const static char PERMISSION_NAME_930[] = "ohos.permission.automotive.GET_CLUSTER_INFO";
const static char PERMISSION_NAME_931[] = "ohos.permission.automotive.SET_CLUSTER_CMD";
const static char PERMISSION_NAME_932[] = "ohos.permission.automotive.SET_MMS_CMD";
const static char PERMISSION_NAME_933[] = "ohos.permission.automotive.GET_MMS_INFO";
const static char PERMISSION_NAME_934[] = "ohos.permission.automotive.GET_XCALL_INFO";
const static char PERMISSION_NAME_935[] = "ohos.permission.automotive.SET_XCALL_CMD";
const static char PERMISSION_NAME_936[] = "ohos.permission.automotive.SET_SECBOX_CMD";
const static char PERMISSION_NAME_937[] = "ohos.permission.automotive.GET_SECBOX_INFO";
const static char PERMISSION_NAME_938[] = "ohos.permission.automotive.RECV_HUAP_INFO";
const static char PERMISSION_NAME_939[] = "ohos.permission.automotive.SEND_HUAP_MSG";
const static char PERMISSION_NAME_940[] = "ohos.permission.CAPTURE_PLAYBACK_PRIVATE";
const static char PERMISSION_NAME_941[] = "ohos.permission.vehicle.VEHICLE_THERMAL";
const static char PERMISSION_NAME_942[] = "ohos.permission.vehicle.ACCESS_CAR_SECURITY_PRIVACY";
const static char PERMISSION_NAME_943[] = "ohos.permission.vehicle.CAR_SECURITY_PRIVACY_SET_PRIVACY_CONSENT";
const static char PERMISSION_NAME_944[] = "ohos.permission.vehicle.CAR_SECURITY_PRIVACY_SET_DRIVER_SEAT_PRIVACY";
const static char PERMISSION_NAME_945[] = "ohos.permission.vehicle.CAR_SECURITY_PRIVACY_SET_CLEAR_TRACE";
const static char PERMISSION_NAME_946[] = "ohos.permission.vehicle.CAR_SECURITY_PRIVACY_SET_SENSORTYPE_STATE";
const static char PERMISSION_NAME_947[] = "ohos.permission.vehicle.CAR_SECURITY_PRIVACY_SET_REMOTELOCATION";
const static char PERMISSION_NAME_948[] = "ohos.permission.vehicle.CAR_SECURITY_PRIVACY_ANONYMIZE_VOICE";
const static char PERMISSION_NAME_949[] = "ohos.permission.kernel.SUPPORT_LOCAL_PLUGIN";
const static char PERMISSION_NAME_950[] = "ohos.permission.ARKWEBCORE_SYS_CAP";
const static char PERMISSION_NAME_951[] = "ohos.permission.ENTERPRISE_MANAGE_BACKUP";
const static char PERMISSION_NAME_952[] = "ohos.permission.GET_ENTERPRISE_UNLOCK_CONFIGS";
const static char PERMISSION_NAME_953[] = "ohos.permission.MANAGE_ENTERPRISE_UNLOCK_CONFIGS";
const static char PERMISSION_NAME_954[] = "ohos.permission.HDC_REPORT_INFO";
const static char PERMISSION_NAME_955[] = "ohos.permission.ACCESS_DIGITAL_IDENTITY";
const static char PERMISSION_NAME_956[] = "ohos.permission.FORM_CUSTOM_CONFIG";
const static char PERMISSION_NAME_957[] = "ohos.permission.ACCESS_GAME_BUDDY_SERVICE";
const static char PERMISSION_NAME_958[] = "ohos.permission.ENTERPRISE_SPACE_FILE_TRANSFER_DATA_ACCESS";
const static char PERMISSION_NAME_959[] = "ohos.permission.vehicle.ACCESS_HUD_SERVICE";
const static char PERMISSION_NAME_960[] = "ohos.permission.vehicle.MDCS_SEAMLESS_SHOW";
const static char PERMISSION_NAME_961[] = "ohos.permission.vehicle.DISTRACTION_STRATEGY";
const static char PERMISSION_NAME_962[] = "ohos.permission.vehicle.VEHICLE_CONTROL_STRATEGY";
const static char PERMISSION_NAME_963[] = "ohos.permission.CAPTURE_PLAYBACK_DOWNLINK";
const static char PERMISSION_NAME_964[] = "ohos.permission.UPDATE_FORM_CROSS_BUNDLE";
const static char PERMISSION_NAME_965[] = "ohos.permission.MANAGE_SANDBOX_BUNDLE";
const static char PERMISSION_NAME_966[] = "ohos.permission.DETECT_DEVICE";
const static char PERMISSION_NAME_967[] = "ohos.permission.MUTE_VOIP_CAPTURE";
const static char PERMISSION_NAME_968[] = "ohos.permission.MUTE_VOIP_PLAYBACK";
const static char PERMISSION_NAME_969[] = "ohos.permission.VOIP_CAPTURE_CONCURRENCY";
const static char PERMISSION_NAME_970[] = "ohos.permission.ACCESS_ASSOCIATE_ASSISTANT";
const static char PERMISSION_NAME_971[] = "ohos.permission.ACCESS_SE_KEY";
const static char PERMISSION_NAME_972[] = "ohos.permission.ENABLE_GWPASAN_INNER";
const static char PERMISSION_NAME_973[] = "ohos.permission.KERNEL_ATM_SELF_USE";
const static char PERMISSION_NAME_974[] = "ohos.permission.MANUAL_ATM_SELF_USE";
static PermissionBriefDef g_permList[] = {
{
    .permissionName = PERMISSION_NAME_0,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_1,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_2,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_3,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_4,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_5,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_6,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_7,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_8,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_9,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_10,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_11,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_12,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_13,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_14,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_15,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_16,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_17,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_18,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_19,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_20,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_21,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_22,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_23,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_24,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_25,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_26,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_27,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_28,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_29,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_30,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_31,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_32,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_33,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_34,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_35,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_36,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_37,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_38,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_39,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_40,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_41,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_42,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_43,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_44,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_45,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_46,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_47,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_48,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_49,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_50,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_51,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_52,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_53,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_54,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_55,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_56,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_57,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_58,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_59,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_60,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_61,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_62,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_63,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_64,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_65,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_66,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_67,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_68,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_69,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_70,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_71,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_72,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_73,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_74,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_75,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_76,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_77,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_78,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_79,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_80,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_81,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_82,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_83,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_84,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_85,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_86,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_87,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_88,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_89,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_90,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_91,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_92,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_93,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_94,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_95,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_96,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_97,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_98,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_99,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_100,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_101,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_102,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_103,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_104,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_105,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_106,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_107,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_108,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_109,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_110,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_111,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_112,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_113,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_114,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_115,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_116,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_117,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_118,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_119,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_120,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_121,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_122,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_123,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_124,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_125,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_126,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_127,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_128,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_129,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_130,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_131,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_132,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_133,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_134,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_135,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_136,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_137,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_138,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_139,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_140,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_141,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_142,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_143,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_144,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_145,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_146,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_147,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_148,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_149,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_150,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_151,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_152,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_153,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_154,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_155,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_156,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_157,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_158,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_159,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_160,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_161,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_162,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_163,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_164,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_165,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_166,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_167,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_168,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_169,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_170,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_171,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_172,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_173,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_174,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_175,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_176,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_177,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_178,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_179,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_180,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_181,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_182,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_183,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_184,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_185,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_186,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_187,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_188,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_189,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_190,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_191,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_192,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_193,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_194,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_195,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_196,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_197,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_198,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_199,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_200,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_201,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_202,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_203,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_204,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_205,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_206,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_207,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_208,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_209,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_210,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_211,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_212,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_213,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_214,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_215,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_216,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_217,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_218,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_219,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_220,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_221,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_222,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_223,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_224,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_225,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_226,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_227,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_228,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_229,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_230,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_231,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_232,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_233,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_234,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_235,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_236,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_237,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_238,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_239,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_240,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_241,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_242,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_243,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_244,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_245,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_246,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_247,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_248,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_249,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_250,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = true,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_251,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_252,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_253,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_254,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_255,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_256,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_257,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_258,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_259,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_260,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_261,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_262,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_263,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_264,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_265,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_266,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_267,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_268,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_269,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_270,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_271,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_272,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_273,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_274,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_275,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_276,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_277,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_278,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_279,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_280,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_281,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_282,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_283,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_284,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_285,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_286,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_287,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_288,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_289,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_290,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_291,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_292,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_293,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_294,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_295,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_296,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_297,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_298,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_299,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_300,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_301,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_302,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_303,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_304,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_305,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_306,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_307,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_308,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_309,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_310,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_311,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_312,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_313,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_314,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_315,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_316,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_317,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_318,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_319,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_320,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_321,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_322,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_323,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_324,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_325,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_326,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_327,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_328,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_329,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_330,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_331,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_332,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_333,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_334,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_335,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_336,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_337,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_338,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_339,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_340,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_341,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_342,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_343,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_344,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_345,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_346,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_347,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_348,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_349,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_350,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_351,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_352,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_353,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_354,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_355,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_356,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_357,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_358,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_359,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_360,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_361,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_362,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_363,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_364,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_365,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_366,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_367,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_368,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_369,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_370,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_371,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_372,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_373,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_374,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_375,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_376,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_377,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_378,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_379,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_380,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_381,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_382,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_383,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_384,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_385,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_386,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_387,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_388,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_389,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_390,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_391,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_392,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_393,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_394,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_395,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_396,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_397,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_398,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_399,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_400,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_401,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_402,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_403,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_404,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_405,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_406,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_407,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_408,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_409,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_410,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_411,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_412,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_413,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_414,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_415,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_416,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_417,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_418,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_419,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_420,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_421,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_422,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_423,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_424,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_425,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_426,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_427,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_428,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_429,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_430,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_431,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_432,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_433,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_434,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_435,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_436,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_437,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_438,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_439,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_440,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_441,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_442,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_443,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_444,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_445,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_446,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_447,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_448,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_449,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_450,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_451,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_452,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_453,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_454,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_455,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_456,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_457,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_458,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_459,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_460,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_461,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_462,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_463,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_464,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_465,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_466,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_467,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_468,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_469,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_470,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_471,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_472,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_473,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_474,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_475,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_476,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_477,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_478,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_479,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_480,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_481,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_482,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_483,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_484,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_485,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_486,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_487,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_488,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_489,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_490,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_491,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_492,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_493,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_494,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = true,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_495,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_496,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_497,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_498,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_499,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_500,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_501,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_502,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_503,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_504,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_505,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_506,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_507,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_508,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_509,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_510,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_511,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_512,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_513,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_514,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_515,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_516,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_517,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_518,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_519,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_520,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_521,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_522,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_523,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_524,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_525,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_526,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_527,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_528,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_529,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_530,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_531,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_532,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_533,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_534,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_535,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_536,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_537,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_538,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_539,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_540,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_541,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_542,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_543,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_544,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_545,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_546,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_547,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_548,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_549,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_550,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_551,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_552,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_553,
    .grantMode = USER_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_554,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_555,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_556,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_557,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_558,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_559,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_560,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_561,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_562,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_563,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_564,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_565,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_566,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_567,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_568,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_569,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_570,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_571,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_572,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_573,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_574,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_575,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_576,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_577,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_578,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_579,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_580,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_581,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_582,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_583,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_584,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_585,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_586,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_587,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_588,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_589,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_590,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_591,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_592,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_593,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_594,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_595,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_596,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_597,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_598,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_599,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_600,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_601,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_602,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_603,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_604,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_605,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_606,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_607,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_608,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_609,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_610,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_611,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_612,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_613,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_614,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_615,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_616,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_617,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_618,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_619,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_620,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_621,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_622,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_623,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_624,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_625,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_626,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_627,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_628,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_629,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_630,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_631,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_632,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_633,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_634,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_635,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_636,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_637,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_638,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_639,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_640,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_641,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_642,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_643,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_644,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_645,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_646,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_647,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_648,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_649,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_650,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_651,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_652,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_653,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_654,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_655,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_656,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_657,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_658,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_659,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_660,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_661,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_662,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_663,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_664,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_665,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_666,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_667,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_668,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_669,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_670,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_671,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_672,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_673,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_674,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_675,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_676,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_677,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_678,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_679,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_680,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_681,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_682,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_683,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_684,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_685,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_686,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_687,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_688,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_689,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_690,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_691,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_692,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_693,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_694,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_695,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_696,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_697,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_698,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_699,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_700,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_701,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_702,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_703,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_704,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_705,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_706,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_707,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_708,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_709,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_710,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_711,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_712,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_713,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_714,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_715,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_716,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_717,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_718,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_719,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_720,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_721,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_722,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_723,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_724,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_725,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_726,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_727,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_728,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_729,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_730,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_731,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_732,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_733,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_734,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_735,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_736,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_737,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_738,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_739,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_740,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_741,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_742,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_743,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_744,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_745,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_746,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_747,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_748,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_749,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = true,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_750,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_751,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_752,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_753,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_754,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_755,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_756,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_757,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_758,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_759,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_760,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_761,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_762,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_763,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_764,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_765,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_766,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_767,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_768,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_769,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_770,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_771,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_772,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_773,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_774,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_775,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_776,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_777,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_778,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_779,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_780,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_781,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_782,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_783,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_784,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_785,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_786,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_787,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_788,
    .grantMode = MANUAL_SETTINGS,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_789,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_790,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_791,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_792,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_793,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_794,
    .grantMode = MANUAL_SETTINGS,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_795,
    .grantMode = MANUAL_SETTINGS,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_796,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_797,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_798,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_799,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_800,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_801,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_802,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_803,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_804,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_805,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_806,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_807,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_808,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_809,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_810,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_811,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_812,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_813,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_814,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_815,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_816,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_817,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_818,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_819,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_820,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_821,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_822,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_823,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_824,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_825,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_826,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_827,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_828,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_829,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_830,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_831,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_832,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_833,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_834,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_835,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_836,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_837,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_838,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_839,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_840,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_841,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_842,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_843,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_844,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_845,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_846,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_847,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_848,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_849,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_850,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_851,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_852,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_853,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_854,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_855,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_856,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_857,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_858,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_859,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_860,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_861,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_862,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_863,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_864,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_865,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_866,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_867,
    .grantMode = MANUAL_SETTINGS,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_868,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_869,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_870,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_871,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_872,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_873,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_874,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_875,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_876,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_877,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_878,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_879,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_880,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_881,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_882,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_883,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_884,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_885,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_886,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_887,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_888,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_889,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_890,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_891,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_892,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_893,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_894,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_895,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_896,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_897,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_898,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_899,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_900,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_901,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_902,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_903,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_904,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_905,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_906,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_907,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_908,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_909,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_910,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_911,
    .grantMode = USER_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_912,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_913,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_914,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_915,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_916,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_917,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_918,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_919,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_920,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_921,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_922,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_923,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_924,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_925,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = MDM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_926,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_927,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_928,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_929,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_930,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_931,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_932,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_933,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_934,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_935,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_936,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_937,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_938,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_939,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_940,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_941,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_942,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = false,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_943,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_944,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_945,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_946,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_947,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_948,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_949,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = true,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_950,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_951,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = ENTERPRISE_NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_952,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_953,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_954,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_955,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_956,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_957,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_958,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_959,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_960,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_961,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_962,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_963,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_964,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_965,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = false
},
{
    .permissionName = PERMISSION_NAME_966,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_967,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_968,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_969,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_970,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_971,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_BASIC,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_972,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SERVICE,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_973,
    .grantMode = SYSTEM_GRANT,
    .availableLevel = APL_SYSTEM_CORE,
    .availableType = SYSTEM,
    .provisionEnable = true,
    .distributedSceneEnable = true,
    .isKernelEffect = true,
    .hasValue = true,
    .isEnable = true
},
{
    .permissionName = PERMISSION_NAME_974,
    .grantMode = MANUAL_SETTINGS,
    .availableLevel = APL_NORMAL,
    .availableType = NORMAL,
    .provisionEnable = true,
    .distributedSceneEnable = false,
    .isKernelEffect = false,
    .hasValue = false,
    .isEnable = true
},
};

const static char* PERMISSION_DEFINITION_VERSION = "fae6948a3ad48070c9a55a423332c3c355397c2c36d991c4a3a5e3cbc106b70e";
const static uint32_t MAX_PERM_SIZE = sizeof(g_permList) / sizeof(PermissionBriefDef);
} // namespace AccessToken
} // namespace Security
} // namespace OHOS
#endif // PERMISSION_DEFINITION_PARSER_H
