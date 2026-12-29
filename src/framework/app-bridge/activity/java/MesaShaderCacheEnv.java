/*
 * MesaShaderCacheEnv.java
 *
 * Configures MESA_SHADER_CACHE_DIR at application bind to point at this
 * process's own verified writable cache directory (<dataDir>/cache) before any
 * HWUI / EGL / OpenGL ES / Flutter / Unity / WebView thread initializes Mesa.
 *
 * Why: OpenHarmony's /system/lib64/libEGL_mesa.so compiles in the native HAP
 * sandbox path "/data/storage/el2/base/cache/" as its fallback when
 * MESA_SHADER_CACHE_DIR is unset. Android app processes run under their own
 * /data/app/el2/<userId>/base/<pkg> data directory and lack write access to
 * /data/storage/el2/base/cache/, causing Mesa to log
 * "Failed to create /data/storage/el2/base/cache//mesa_shader_cache_db for
 * shader cache (Permission denied)---disabling." and recompile GLSL shaders
 * from scratch on every launch.
 *
 * Security / isolation:
 *  - Runs strictly after Zygote setuid, using ONLY this process's own
 *    ApplicationInfo.dataDir.
 *  - Rejects relative paths, NUL bytes, path traversal (".."), "/nonexistent*"
 *    redacted placeholders, and symlinked cache directories.
 *  - Respects any pre-existing non-empty MESA_SHADER_CACHE_DIR (overwrite=false).
 */
package adapter.activity;

import android.system.ErrnoException;
import android.system.Os;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;

public final class MesaShaderCacheEnv {

    static final String ENV_MESA_SHADER_CACHE_DIR = "MESA_SHADER_CACHE_DIR";
    static final String CACHE_SUBDIR = "cache";

    private MesaShaderCacheEnv() {
    }

    interface EnvOps {
        String getenv(String name);
        void setenv(String name, String value, boolean overwrite) throws Exception;
        boolean mkdirs(File dir);
        boolean canWrite(File dir);
        boolean isSymbolicLink(Path path);
    }

    private static final EnvOps SYSTEM_OPS = new EnvOps() {
        @Override
        public String getenv(String name) {
            return System.getenv(name);
        }

        @Override
        public void setenv(String name, String value, boolean overwrite) throws ErrnoException {
            Os.setenv(name, value, overwrite);
        }

        @Override
        public boolean mkdirs(File dir) {
            return dir.mkdirs();
        }

        @Override
        public boolean canWrite(File dir) {
            return dir.canWrite();
        }

        @Override
        public boolean isSymbolicLink(Path path) {
            return Files.isSymbolicLink(path);
        }
    };

    public static String configureAtBind(String dataDir) {
        return configureAtBind(dataDir, SYSTEM_OPS);
    }

    static String configureAtBind(String dataDir, EnvOps ops) {
        if (ops == null) return "skip:no-ops";
        String existing = ops.getenv(ENV_MESA_SHADER_CACHE_DIR);
        if (existing != null && !existing.isEmpty()) {
            return "kept";
        }
        String normalizedData = validateDataDir(dataDir);
        if (normalizedData == null) {
            return "skip:invalid-data-dir";
        }
        File data = new File(normalizedData);
        if (!data.isDirectory() || ops.isSymbolicLink(data.toPath())) {
            return "skip:missing-data-dir";
        }
        File cache = new File(data, CACHE_SUBDIR);
        if (ops.isSymbolicLink(cache.toPath())) {
            return "skip:symlink-cache-dir";
        }
        if (!cache.exists() && !ops.mkdirs(cache) && !cache.isDirectory()) {
            return "skip:mkdir-failed";
        }
        if (ops.isSymbolicLink(cache.toPath()) || !cache.isDirectory() || !ops.canWrite(cache)) {
            return "skip:unwritable-cache-dir";
        }
        String cachePath = cache.toPath().normalize().toString();
        try {
            ops.setenv(ENV_MESA_SHADER_CACHE_DIR, cachePath, false);
            return "set:" + cachePath;
        } catch (Exception e) {
            return "skip:setenv-failed";
        }
    }

    static String validateDataDir(String dataDir) {
        if (dataDir == null || dataDir.isEmpty() || !dataDir.startsWith("/")
                || dataDir.indexOf('\0') >= 0) {
            return null;
        }
        String trimmed = dataDir;
        while (trimmed.length() > 1 && trimmed.endsWith("/")) {
            trimmed = trimmed.substring(0, trimmed.length() - 1);
        }
        if (trimmed.equals("/")) {
            return null;
        }
        String normalized;
        try {
            normalized = Path.of(trimmed).normalize().toString();
        } catch (RuntimeException invalid) {
            return null;
        }
        if (!normalized.equals(trimmed) || normalized.equals("/")
                || normalized.startsWith("/nonexistent")) {
            return null;
        }
        return normalized;
    }
}
