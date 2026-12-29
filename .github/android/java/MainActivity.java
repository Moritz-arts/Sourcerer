package io.github.moritzarts.sourcerer;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.DocumentsContract;
import android.provider.Settings;
import android.util.SparseArray;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import org.json.JSONException;
import org.json.JSONObject;

/** The window: Sourcerer's page, and over it the login windows Python opens (webview.create_window). */
public class MainActivity extends Activity {
    private static final int FOLDER = 1, ACCESS = 2, FILE = 3;
    private FrameLayout root;
    private WebView page;
    private View splash;
    private TextView status;
    private final SparseArray<View> windows = new SparseArray<>();      // a login window's number -> its bar and page
    private int asked;                       // the folder question waiting for its answer
    private String picked;                   // the folder chosen, while access to it is asked for
    private ValueCallback<Uri[]> upload;     // an <input type=file> waiting for its file

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        Server.ui = this;
        root = new FrameLayout(this);
        setContentView(root);
        splash();
        String want = Build.VERSION.SDK_INT >= 33 ? Manifest.permission.POST_NOTIFICATIONS
            : Build.VERSION.SDK_INT < 30 ? Manifest.permission.WRITE_EXTERNAL_STORAGE : null;
        if (want != null && saved == null) requestPermissions(new String[] {want}, 0);
        Intent server = new Intent(this, Server.class);
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(server); else startService(server);
        if (Server.live != null && Server.url != null) Server.live.unlock(this::showPage);
    }

    @Override protected void onDestroy() {
        closeWindows();
        if (Server.ui == this) Server.ui = null;
        if (page != null) page.destroy();
        super.onDestroy();
    }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    // ---- what is on the screen -------------------------------------------------------------------------------------------------

    private void splash() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(24), dp(24), dp(24), dp(24));
        box.setBackgroundColor(getColor(R.color.bar));
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.mipmap.ic_launcher);
        box.addView(logo, dp(96), dp(96));
        status = new TextView(this);
        status.setTextColor(getColor(R.color.text));
        status.setTextIsSelectable(true);
        status.setPadding(0, dp(16), 0, 0);
        box.addView(status);
        splash = box;
        root.addView(splash);
        showStatus();
    }

    void showStatus() {
        if (splash == null) {                                      // Python ended and starts again: the old page goes
            if (page != null) { root.removeView(page); page.destroy(); page = null; }
            splash();
        }
        status.setText(Server.status);
    }

    void showPage() {
        if (Server.url == null || page != null) return;
        page = webView(0);
        root.addView(page, 0);
        page.loadUrl(Server.url);
    }

    void openWindow(int win, String title, String url) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackgroundColor(getColor(R.color.bar));
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = new TextView(this);
        name.setText(title);
        name.setTextColor(getColor(R.color.text));
        name.setSingleLine(true);
        name.setPadding(dp(16), 0, 0, 0);
        bar.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
        ImageButton close = new ImageButton(this, null, android.R.attr.borderlessButtonStyle);
        close.setImageResource(android.R.drawable.ic_menu_close_clear_cancel);
        close.setColorFilter(getColor(R.color.text));
        close.setContentDescription("Close");
        close.setOnClickListener(v -> closeWindow(win));
        bar.addView(close, dp(52), dp(48));
        box.addView(bar);
        WebView login = webView(win);
        box.addView(login, new LinearLayout.LayoutParams(-1, 0, 1));
        boolean first = windows.size() == 0;
        windows.put(win, box);
        root.addView(box);
        // A login starts from nothing, as in the desktop's private window: with the last login's cookies the site would show its member
        // page at once, and one that ran out would be saved again. Only while no other login is open -- it needs its own.
        if (first) CookieManager.getInstance().removeAllCookies(done -> { if (Server.live != null) Server.live.unlock(() -> login.loadUrl(url)); });
        else login.loadUrl(url);
    }

    void closeWindow(int win) {
        View box = windows.get(win);
        if (box == null) return;
        windows.remove(win);
        root.removeView(box);
        web(box).destroy();
        if (Server.live != null) Server.live.tell("{\"event\":\"closed\",\"win\":" + win + "}");
    }

    void closeWindows() { while (windows.size() > 0) closeWindow(windows.keyAt(0)); }

    private static WebView web(View box) { return (WebView) ((ViewGroup) box).getChildAt(1); }

    private WebView view(int win) { return win == 0 ? page : windows.get(win) == null ? null : web(windows.get(win)); }

    @SuppressLint("SetJavaScriptEnabled")
    private WebView webView(int win) {
        WebView w = new WebView(this);
        w.setBackgroundColor(getColor(R.color.bar));
        w.setLayoutParams(new FrameLayout.LayoutParams(-1, -1));
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setTextZoom(100);
        // As Chrome on this phone names itself: sign-in pages refuse one that says it is a WebView. (Cloudflare's pass is bound to this name; it is saved with the login.)
        s.setUserAgentString(s.getUserAgentString().replace("; wv)", ")").replaceFirst("Version/\\S+ ", ""));
        CookieManager.getInstance().setAcceptThirdPartyCookies(w, true);
        w.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String to = r.getUrl().toString();
                if (win == 0 && (Server.url == null || !to.startsWith(Server.url))) { browse(to); return true; }
                return !to.startsWith("http");                     // (a login page that would open the site's own app: the login has to happen here)
            }
            @Override public void onPageFinished(WebView v, String url) {
                if (win == 0 && splash != null) { root.removeView(splash); splash = null; }
            }
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                if (win > 0) closeWindow(win); else recreate();     // (out of memory: without this the whole app would end)
                return true;
            }
        });
        w.setWebChromeClient(new WebChromeClient() {
            private View full;
            private CustomViewCallback leave;
            @Override public void onShowCustomView(View v, CustomViewCallback c) {       // a clip in full screen
                full = v;
                leave = c;
                root.addView(v, new FrameLayout.LayoutParams(-1, -1));
                getWindow().addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                v.setBackgroundColor(0xFF000000);
            }
            @Override public void onHideCustomView() {
                root.removeView(full);
                getWindow().clearFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                leave.onCustomViewHidden();
            }
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> to, FileChooserParams p) {
                if (upload != null) upload.onReceiveValue(null);
                upload = to;
                startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE), FILE);
                return true;
            }
        });
        return w;
    }

    /** Back: a login window, then whatever the page has open (app.js, phoneBack), then the app goes behind the others and runs on. */
    @Override public void onBackPressed() {
        if (windows.size() > 0) {
            int win = windows.keyAt(windows.size() - 1);
            WebView w = view(win);
            if (w.canGoBack()) w.goBack(); else closeWindow(win);
        } else if (page == null) {
            moveTaskToBack(true);
        } else {
            page.evaluateJavascript("!!(window.phoneBack && phoneBack())", took -> { if (!"true".equals(took)) moveTaskToBack(true); });
        }
    }

    // ---- what Python asks for (Server.hear) -------------------------------------------------------------------------------------

    void hear(JSONObject said, int id, int win) throws JSONException {
        WebView w = view(win);
        switch (said.getString("do")) {
            case "js":
                if (w == null) Server.live.answer(id, null);
                else w.evaluateJavascript(said.getString("code"), value -> { if (Server.live != null) Server.live.answer(id, value); });
                break;
            case "url":
                Server.live.answer(id, w == null || w.getUrl() == null ? null : JSONObject.quote(w.getUrl()));
                break;
            case "load":
                if (w != null) w.loadUrl(said.getString("url"));
                break;
            case "close":
                closeWindow(win);
                break;
            case "browse":
                browse(said.getString("url"));
                break;
            case "show":
                show(said.getString("path"));
                break;
            case "folder":
                asked = id;
                go(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), FOLDER);
                break;
        }
    }

    private void browse(String url) {
        if (url.matches("https?://.*")) go(new Intent(Intent.ACTION_VIEW, Uri.parse(url)), 0);
    }

    /** A folder in the phone's file manager. */
    private void show(String path) {
        String shared = Environment.getExternalStorageDirectory().getPath() + "/";
        if (!path.startsWith(shared)) { toast(path); return; }
        Uri uri = DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:" + path.substring(shared.length()));
        go(new Intent(Intent.ACTION_VIEW).setDataAndType(uri, DocumentsContract.Document.MIME_TYPE_DIR).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), 0);
    }

    private void go(Intent what, int code) {
        try {
            if (code == 0) startActivity(what); else startActivityForResult(what, code);
        } catch (ActivityNotFoundException e) {
            toast("No app on this phone can open that.");
            if (code != 0) onActivityResult(code, RESULT_CANCELED, null);
        }
    }

    private void toast(String text) { Toast.makeText(this, text, Toast.LENGTH_LONG).show(); }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        Uri uri = result == RESULT_OK && data != null ? data.getData() : null;
        if (code == FILE) {
            if (upload != null) upload.onReceiveValue(uri == null ? null : new Uri[] {uri});
            upload = null;
        } else if (code == FOLDER) {
            picked = uri == null ? null : path(uri);
            if (uri != null && picked == null) toast("Sourcerer can only use folders on this phone or its memory card.");
            if (picked != null && !allowed(picked)) {
                toast("Allow Sourcerer to use all files, so it can put pictures in this folder.");
                go(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:" + getPackageName())), ACCESS);
            } else answerFolder();
        } else if (code == ACCESS) {
            if (picked != null && !allowed(picked)) picked = null;
            answerFolder();
        }
    }

    private void answerFolder() {
        if (Server.live != null) Server.live.answer(asked, picked == null ? null : JSONObject.quote(picked));
        picked = null;
    }

    /** Download and Documents are open to every app since Android 11, everything else needs "All files access". */
    private static boolean allowed(String path) {
        if (Build.VERSION.SDK_INT < 30 || Environment.isExternalStorageManager()) return true;
        for (String open : new String[] {Environment.DIRECTORY_DOWNLOADS, Environment.DIRECTORY_DOCUMENTS})
            if ((path + "/").startsWith(Environment.getExternalStoragePublicDirectory(open).getPath() + "/")) return true;
        return false;
    }

    /** The picked folder as a path: Python writes files, not documents. null: a cloud folder, which has none. */
    private static String path(Uri tree) {
        String id = DocumentsContract.getTreeDocumentId(tree);
        if (id.startsWith("raw:")) return id.substring(4);
        int colon = id.indexOf(':');
        if (colon < 0 || !"com.android.externalstorage.documents".equals(tree.getAuthority())) return null;
        String volume = id.substring(0, colon);
        File at = "primary".equals(volume) ? Environment.getExternalStorageDirectory()
            : "home".equals(volume) ? Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS) : new File("/storage", volume);
        return new File(at, id.substring(colon + 1)).getPath();
    }
}
