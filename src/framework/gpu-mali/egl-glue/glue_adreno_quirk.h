// ============================================================================
// glue_adreno_quirk.h -- RC-74: Adreno 650 Freedreno Mesa notile quirk.
//
// On Qualcomm Adreno 650 (Linux MSM DRM MSM_PARAM_GPU_ID == 650) running
// Mesa 25.0.1 Freedreno, Unity 6000.0 GLES3 games trigger continuous
// a6xx_irq GPU faults (status 00C315E5 -> GL_INNOCENT_CONTEXT_RESET_KHR),
// causing permanent blank/blurred frames.  Setting FD_MESA_DEBUG=notile
// before Mesa loads disables internal Freedreno macro-tiling (keeping GMEM
// hardware binning and winsys swapchains intact) and eliminates the faults,
// while remaining a strict no-op on Adreno 630 (630) and Mali/non-MSM GPUs.
// ============================================================================
#ifndef GLUE_ADRENO_QUIRK_H
#define GLUE_ADRENO_QUIRK_H

#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <unistd.h>

#ifdef __cplusplus
extern "C" {
#endif

// Linux uapi/drm/msm_drm.h: struct drm_msm_param (16 bytes, arm64/x86_64 ABI).
struct glue_drm_msm_param {
    uint32_t pipe;
    uint32_t param;
    uint64_t value;
};

#ifndef __cplusplus
_Static_assert(sizeof(struct glue_drm_msm_param) == 16,
               "struct glue_drm_msm_param must match Linux UAPI (16 bytes)");
#endif

#define GLUE_DRM_RENDER_NODE         "/dev/dri/renderD128"
#define GLUE_DRM_MSM_PIPE_3D0        0x10u
#define GLUE_DRM_MSM_PARAM_GPU_ID    0x01u
#define GLUE_DRM_ADRENO_650_GPU_ID   650u
// DRM_IOCTL_MSM_GET_PARAM = _IOWR('d', DRM_COMMAND_BASE + 0x00, struct drm_msm_param)
#define GLUE_DRM_IOCTL_MSM_GET_PARAM _IOWR('d', 0x40, struct glue_drm_msm_param)

typedef void (*glue_adreno_warn_fn)(const char *msg);

struct glue_adreno_quirk_ops {
    char *(*getenv_fn)(const char *name);
    int (*setenv_fn)(const char *name, const char *value, int overwrite);
    int (*open_fn)(const char *path, int flags);
    int (*ioctl_fn)(int fd, unsigned long req, void *arg);
    int (*close_fn)(int fd);
    glue_adreno_warn_fn warn_fn;
};

// Probes /dev/dri/renderD128 via DRM_IOCTL_MSM_GET_PARAM(MSM_PIPE_3D0,
// MSM_PARAM_GPU_ID).  When gpu_id == 650 and FD_MESA_DEBUG is unset, sets
// FD_MESA_DEBUG=notile (overwrite=0), logs one warning, and returns 1.
// Returns 0 in all other cases (override already set, non-650 GPU, non-MSM
// DRM device, missing render node, or setenv failure).
static inline int glue_apply_adreno650_mesa_quirk_with_ops(
    const struct glue_adreno_quirk_ops *ops)
{
    struct glue_drm_msm_param qp;
    int fd;
    int rc;

    if (ops == NULL || ops->getenv_fn == NULL || ops->setenv_fn == NULL ||
        ops->open_fn == NULL || ops->ioctl_fn == NULL || ops->close_fn == NULL) {
        return 0;
    }

    if (ops->getenv_fn("FD_MESA_DEBUG") != NULL) {
        return 0;
    }

    fd = ops->open_fn(GLUE_DRM_RENDER_NODE, O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        return 0;
    }

    qp.pipe = GLUE_DRM_MSM_PIPE_3D0;
    qp.param = GLUE_DRM_MSM_PARAM_GPU_ID;
    qp.value = 0;

    rc = ops->ioctl_fn(fd, (unsigned long)GLUE_DRM_IOCTL_MSM_GET_PARAM, &qp);
    (void)ops->close_fn(fd);

    if (rc == 0 && qp.value == GLUE_DRM_ADRENO_650_GPU_ID) {
        if (ops->setenv_fn("FD_MESA_DEBUG", "notile", 0) == 0) {
            if (ops->warn_fn != NULL) {
                ops->warn_fn("RC-74: Adreno 650 MSM DRM detected (gpu_id=650); "
                             "set FD_MESA_DEBUG=notile before GPU driver load");
            }
            return 1;
        }
    }
    return 0;
}

static inline int glue_adreno_posix_open(const char *path, int flags)
{
    return open(path, flags);
}

static inline int glue_adreno_posix_ioctl(int fd, unsigned long req, void *arg)
{
    return ioctl(fd, req, arg);
}

static inline int glue_apply_adreno650_mesa_quirk(glue_adreno_warn_fn warn_fn)
{
    const struct glue_adreno_quirk_ops ops = {
        .getenv_fn = getenv,
        .setenv_fn = setenv,
        .open_fn = glue_adreno_posix_open,
        .ioctl_fn = glue_adreno_posix_ioctl,
        .close_fn = close,
        .warn_fn = warn_fn,
    };
    return glue_apply_adreno650_mesa_quirk_with_ops(&ops);
}

#ifdef __cplusplus
}
#endif

#endif  // GLUE_ADRENO_QUIRK_H
