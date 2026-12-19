/*
 * OH adaptation for zygote-x — process bootstrap performed before AOSP's
 * app_process does anything else.
 *
 * Design: doc/design/infra/zygote_x_design_v2.html, section G1 ("入口与身份").
 *
 * The implementation lives in its own file rather than inside app_main.cpp so
 * the diff against the AOSP original stays at one include plus one call, which
 * survives upstream source drift.  Everything OH-specific is on this side of
 * the boundary.
 */

#ifndef OH_ZYGOTE_BOOTSTRAP_H
#define OH_ZYGOTE_BOOTSTRAP_H

namespace android {

/*
 * Seeds the environment, bridges the init-provided socket and brings up the
 * system property area.  Must be the first statement of main(): AndroidRuntime
 * treats several of these environment variables as fatal-if-missing
 * (AndroidRuntime.cpp:1216-1231) and app_main aborts without a cpu abilist
 * property (app_main.cpp:313-318).
 *
 * Never fails the process on its own: each step reports through logging so a
 * failure is diagnosable at the step that caused it rather than as a later
 * unexplained abort.
 */
void OhZygoteBootstrap();

}  // namespace android

#endif  // OH_ZYGOTE_BOOTSTRAP_H
