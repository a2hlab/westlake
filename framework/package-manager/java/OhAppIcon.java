package adapter.packagemanager;

import android.content.pm.ApplicationInfo;
import android.content.pm.PackageParser;
import android.content.res.AssetManager;
import android.content.res.Resources;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.drawable.AdaptiveIconDrawable;
import android.graphics.drawable.Drawable;
import android.util.DisplayMetrics;

import java.io.ByteArrayOutputStream;
import java.io.File;

/**
 * An installed app's label and launcher icon, for its managed OH bundle (OhManagedBundle), read from its published
 * APKs the way Android's launcher reads them: the application's label and icon resolved against the APKs' own
 * resources, the icon drawn at a launcher size. An adaptive icon draws its background and foreground layers and is
 * cut to its visible 72 of 108 dp, as Android's launchers mask it, before OH's home screen rounds it.
 *
 * On a PC the bundles took these from aapt2 and a converter of the APK's XML drawables, which could not draw every
 * vector or layer (Telegram, Pinterest and Temu showed a letter instead); here the platform draws them.
 */
public final class OhAppIcon {
    static final int SIZE = 192;

    public final String label;
    public final byte[] png;

    private OhAppIcon(String label, byte[] png) {
        this.label = label;
        this.png = png;
    }

    /** The label and icon of the package published in dir (base.apk and its splits). */
    public static OhAppIcon read(File dir, String packageName) throws Exception {
        PackageParser.Package parsed = new PackageParser().parsePackage(dir, 0);
        ApplicationInfo info = parsed.applicationInfo;
        AssetManager assets = new AssetManager();
        assets.addAssetPath(new File(dir, "base.apk").getPath());
        File[] files = dir.listFiles();
        if (files != null) {
            for (File f : files) {
                if (f.getName().startsWith("split_") && f.getName().endsWith(".apk")) assets.addAssetPath(f.getPath());
            }
        }
        DisplayMetrics metrics = new DisplayMetrics();
        metrics.setToDefaults();
        metrics.densityDpi = DisplayMetrics.DENSITY_XXXHIGH;   // the largest launcher icon the APK has
        metrics.density = metrics.densityDpi / 160f;
        Resources res = new Resources(assets, metrics, null);
        String label = null;
        if (info.labelRes != 0) {
            try { label = res.getString(info.labelRes); } catch (Resources.NotFoundException ignored) { }
        }
        if (label == null && info.nonLocalizedLabel != null) label = info.nonLocalizedLabel.toString();
        if (label == null || label.trim().isEmpty()) label = packageName;
        Drawable icon = null;
        int iconRes = info.icon != 0 ? info.icon : 0;
        if (iconRes != 0) {
            try { icon = res.getDrawableForDensity(iconRes, DisplayMetrics.DENSITY_XXXHIGH, null); }
            catch (Resources.NotFoundException ignored) { }
        }
        return new OhAppIcon(label.trim(), png(icon, label));
    }

    static byte[] png(Drawable icon, String label) {
        Bitmap bitmap = Bitmap.createBitmap(SIZE, SIZE, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bitmap);
        if (icon instanceof AdaptiveIconDrawable) {
            AdaptiveIconDrawable adaptive = (AdaptiveIconDrawable) icon;
            // The layers are 108 dp; the launcher shows the middle 72.
            int full = SIZE * 108 / 72, inset = (full - SIZE) / 2;
            Rect bounds = new Rect(-inset, -inset, SIZE + inset, SIZE + inset);
            canvas.drawColor(Color.WHITE);
            for (Drawable layer : new Drawable[] {adaptive.getBackground(), adaptive.getForeground()}) {
                if (layer == null) continue;
                layer.setBounds(bounds);
                layer.draw(canvas);
            }
        } else if (icon != null) {
            icon.setBounds(0, 0, SIZE, SIZE);
            icon.draw(canvas);
        } else {
            // No icon: a tile with the app's initial, so that apps stay told apart.
            int hash = label.hashCode();
            canvas.drawColor(Color.rgb(40 + (hash & 0x7f), 40 + ((hash >> 8) & 0x7f), 40 + ((hash >> 16) & 0x7f)));
            Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
            paint.setColor(Color.WHITE);
            paint.setTextSize(SIZE * 0.55f);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setFakeBoldText(true);
            String initial = label.substring(0, 1).toUpperCase();
            canvas.drawText(initial, SIZE / 2f, SIZE / 2f - (paint.descent() + paint.ascent()) / 2, paint);
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        bitmap.compress(Bitmap.CompressFormat.PNG, 100, out);
        bitmap.recycle();
        return out.toByteArray();
    }
}
