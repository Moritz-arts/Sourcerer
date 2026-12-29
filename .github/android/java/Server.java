package io.github.moritzarts.sourcerer;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.ServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import android.webkit.CookieManager;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.json.JSONException;
import org.json.JSONObject;

/** Sourcerer's Python as a process of its own, kept running by a foreground service: downloads go on while another app is in front.
 *  The two talk over the process's stdin and stdout, one JSON object per line (python/webview.py says what). Everything here but
 *  run() and its helpers happens on the main thread. */
public class Server extends Service {
    static final String QUIT = "quit";
    static final String TAG = "Sourcerer";
    static Server live;             // the running service, and the window while there is one
    static MainActivity ui;
    static String url;              // the page's address, once Python serves it
    static String status = "Starting…";

    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile Process process;
    private Thread runner;
    private String key;
    private boolean quitting, again;
    private PowerManager.WakeLock awake;
    private WifiManager.WifiLock wifi;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public void onCreate() {
        live = this;
        if (Build.VERSION.SDK_INT >= 26)
            getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel("run", "Sourcerer is running", NotificationManager.IMPORTANCE_LOW));
        awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Sourcerer:sync");
        wifi = getApplicationContext().getSystemService(WifiManager.class).createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "Sourcerer:sync");
        awake.setReferenceCounted(false);
        wifi.setReferenceCounted(false);
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, note("Running"), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        else startForeground(1, note("Running"));
        if (intent != null && QUIT.equals(intent.getAction())) {
            quitting = true;
            if (process == null) ended(0, null);
            else tell("{\"event\":\"quit\"}");
        } else {
            tell("{\"event\":\"back\"}");
            if (runner == null) begin();
        }
        return START_NOT_STICKY;
    }

    /** Swiped away: a download still finishes, then Python ends by itself. */
    @Override public void onTaskRemoved(Intent i) { tell("{\"event\":\"gone\"}"); }

    @Override public void onDestroy() {
        live = null;
        awake.release();
        wifi.release();
        if (process != null) process.destroy();
    }

    private Notification note(String text) {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent quit = PendingIntent.getService(this, 1, new Intent(this, Server.class).setAction(QUIT), PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, "run") : new Notification.Builder(this);
        return b.setSmallIcon(R.drawable.ic_note).setColor(0xFF6038F0).setContentTitle("Sourcerer").setContentText(text)
            .setContentIntent(open).setOngoing(true).addAction(new Notification.Action.Builder(null, "Quit", quit).build()).build();
    }

    // ---- the process ----------------------------------------------------------------------------------------------------------

    private void begin() {
        url = null;
        again = false;
        say("Starting…");
        byte[] random = new byte[24];
        new SecureRandom().nextBytes(random);
        StringBuilder hex = new StringBuilder();
        for (byte b : random) hex.append(String.format("%02x", b));
        key = hex.toString();
        runner = new Thread(this::run, "python");
        runner.start();
    }

    private void run() {
        long from = SystemClock.elapsedRealtime();
        int code = -1;
        File console = new File(getFilesDir(), "Userdata/Logs/console.log");
        String trouble = null;
        try {
            File program = unpacked();
            console.getParentFile().mkdirs();
            if (console.length() > 2_000_000) console.delete();
            String libs = getApplicationInfo().nativeLibraryDir;
            ProcessBuilder b = new ProcessBuilder(libs + "/libsourcerer.so");
            Map<String, String> env = b.environment();
            env.put("PYTHONHOME", program.getPath());
            env.put("SOURCERER_APP", program + "/app/app.py");
            env.put("LD_LIBRARY_PATH", libs);
            env.put("HOME", getFilesDir().getPath());                          // Userdata is in it (config.py)
            env.put("TMPDIR", getCacheDir().getPath());
            env.put("SOURCERER_DOWNLOADS", Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS).getPath());
            env.put("SOURCERER_KEY", key);
            b.directory(getFilesDir()).redirectError(ProcessBuilder.Redirect.appendTo(console));
            process = b.start();
            main.post(() -> { if (quitting) tell("{\"event\":\"quit\"}"); });       // (Quit was pressed while the files were unpacked)
            try (BufferedReader in = new BufferedReader(new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
                for (String line; (line = in.readLine()) != null; ) {
                    if (!line.startsWith("{")) continue;
                    JSONObject said = new JSONObject(line);
                    main.post(() -> hear(said));
                }
            }
            code = process.waitFor();
            if (code != 0) trouble = tail(console);
        } catch (Exception e) {
            Log.e(TAG, "Python did not run", e);
            trouble = e.toString();
        }
        boolean early = SystemClock.elapsedRealtime() - from < 20_000;
        int exit = code;
        String why = trouble;
        main.post(() -> ended(early ? exit : 0, why));
    }

    /** Python is gone. code: 0 when it may simply be started again, else it failed right at its start and would again. */
    private void ended(int code, String why) {
        process = null;
        runner = null;
        url = null;
        if (why != null) Log.w(TAG, "Python ended: " + why);
        if (ui != null) ui.closeWindows();
        if (!quitting && code != 0 && !again) {
            say("Sourcerer could not start.\n\n" + why);
        } else if (!quitting && (again || ui != null)) {
            begin();
        } else {
            if (ui != null) ui.finishAndRemoveTask();
            stopForeground(true);
            stopSelf();
        }
    }

    private static String tail(File f) throws IOException {
        try (RandomAccessFile r = new RandomAccessFile(f, "r")) {
            byte[] end = new byte[(int) Math.min(1500, r.length())];
            r.seek(r.length() - end.length);
            r.readFully(end);
            return new String(end, StandardCharsets.UTF_8);
        }
    }

    /** The program's files, unpacked from the APK once per installed version: Python opens them by path. */
    private File unpacked() throws Exception {
        PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
        File program = new File(getFilesDir(), "program"), fresh = new File(getFilesDir(), "program.new"), mark = new File(program, "installed");
        String version = info.versionName + " " + info.lastUpdateTime;
        if (mark.exists() && tail(mark).equals(version)) return program;
        main.post(() -> say("Unpacking Sourcerer…"));
        clear(fresh);
        for (String name : new String[] {"common", new File(getApplicationInfo().nativeLibraryDir).getName().equals("x86_64") ? "x86_64" : "arm64-v8a"})
            try (ZipInputStream zip = new ZipInputStream(getAssets().open(name + ".zip"))) {
                byte[] buffer = new byte[65536];
                for (ZipEntry e; (e = zip.getNextEntry()) != null; ) {
                    File to = new File(fresh, e.getName());
                    to.getParentFile().mkdirs();
                    try (OutputStream out = new FileOutputStream(to)) {
                        for (int n; (n = zip.read(buffer)) > 0; ) out.write(buffer, 0, n);
                    }
                }
            }
        try (OutputStream out = new FileOutputStream(new File(fresh, "installed"))) { out.write(version.getBytes(StandardCharsets.UTF_8)); }
        clear(program);
        if (!fresh.renameTo(program)) throw new IOException("the program's files could not be put in place");
        main.post(() -> say("Starting…"));
        return program;
    }

    private static void clear(File f) {
        File[] inside = f.listFiles();
        if (inside != null) for (File one : inside) clear(one);
        f.delete();
    }

    private void say(String text) {
        status = text;
        if (ui != null) ui.showStatus();
    }

    // ---- the messages -----------------------------------------------------------------------------------------------------------

    void tell(String line) {
        Process p = process;
        if (p == null) return;
        try {
            p.getOutputStream().write((line + "\n").getBytes(StandardCharsets.UTF_8));
            p.getOutputStream().flush();
        } catch (IOException e) {
            Log.i(TAG, "Python does not listen: " + e);
        }
    }

    /** value: JSON text, as evaluateJavascript hands it out; null is no answer. */
    void answer(int id, String value) { tell("{\"id\":" + id + ",\"value\":" + (value == null ? "null" : value) + "}"); }

    private void hear(JSONObject said) {
        int id = said.optInt("id"), win = said.optInt("win");
        try {
            switch (said.getString("do")) {
                case "open":
                    if (win > 0) {
                        if (ui != null) ui.openWindow(win, said.getString("title"), said.getString("url"));
                        else tell("{\"event\":\"closed\",\"win\":" + win + "}");
                        break;
                    }
                    url = said.getString("url");
                    Log.i(TAG, "serving at " + url);
                    unlock(() -> { if (ui != null) ui.showPage(); });
                    break;
                case "cookies": {
                    String all = CookieManager.getInstance().getCookie(said.getString("url"));
                    answer(id, all == null ? null : JSONObject.quote(all));
                    break;
                }
                case "state": {
                    boolean busy = said.getBoolean("busy");
                    if (busy) { awake.acquire(); wifi.acquire(); } else { awake.release(); wifi.release(); }
                    getSystemService(NotificationManager.class).notify(1, note(said.getString("text")));
                    break;
                }
                case "restart":
                    again = true;
                    break;
                default:
                    if (ui != null) ui.hear(said, id, win);
                    else if (id > 0) answer(id, null);
            }
        } catch (JSONException e) {
            Log.w(TAG, "not understood: " + e);
        }
    }

    /** The page's cookie: any app on the phone can reach 127.0.0.1, only this one may use Sourcerer (server.py, _app_only). */
    void unlock(Runnable then) {
        CookieManager.getInstance().setCookie(url, "sourcerer_app=" + key + "; HttpOnly; SameSite=Strict", done -> then.run());
    }
}
