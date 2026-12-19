/* oh-shim common: minimal declaration header for the getcon/freecon subset
 * port (oh_shim_selinux_getcon.c). Signatures match libselinux.
 * OH ipc touches selinux at exactly one call site: ipc_skeleton.cpp GetSid(). */
#ifndef OH_SHIM_SELINUX_SELINUX_H
#define OH_SHIM_SELINUX_SELINUX_H

#ifdef __cplusplus
extern "C" {
#endif

int getcon(char **con);
void freecon(char *con);

#ifdef __cplusplus
}
#endif

#endif /* OH_SHIM_SELINUX_SELINUX_H */
