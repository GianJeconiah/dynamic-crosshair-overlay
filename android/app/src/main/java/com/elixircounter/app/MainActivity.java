package com.elixircounter.app;

import android.app.Activity;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.window.OnBackInvokedDispatcher;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Shows the bundled web app full screen. */
public class MainActivity extends Activity {
    private static final int BG = 0xFF140F24;
    private WebView webView;
    private final ExecutorService http = Executors.newFixedThreadPool(4);

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // Keep the screen on during a match.
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BG);
        webView = new WebView(this);
        webView.setBackgroundColor(BG);
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);

        // Draw edge to edge and pad for the status bar, navigation bar and keyboard.
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets i = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            });
        }

        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true); // saved card costs
        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient()); // shows prompt()/confirm() dialogs
        webView.addJavascriptInterface(new HttpBridge(), "AndroidHttp");
        webView.loadUrl("file:///android_asset/index.html");

        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);
        }
    }

    @Override
    protected void onDestroy() {
        http.shutdownNow();
        super.onDestroy();
    }

    /**
     * Lets the page make API requests (for the deck fetcher) without browser CORS limits.
     * The page only ever loads the app's own bundled files. HTTPS only.
     * Result: window.__androidHttpDone(id, status, body); status 0 means a network error.
     */
    private class HttpBridge {
        @JavascriptInterface
        public void get(String id, String url, String token) {
            http.execute(() -> {
                int status;
                String body;
                HttpURLConnection conn = null;
                try {
                    URL u = new URL(url);
                    if (!"https".equals(u.getProtocol())) throw new IllegalArgumentException("Only https is allowed");
                    conn = (HttpURLConnection) u.openConnection();
                    conn.setConnectTimeout(10000);
                    conn.setReadTimeout(15000);
                    conn.setRequestProperty("Accept", "application/json");
                    if (token != null && !token.isEmpty()) conn.setRequestProperty("Authorization", "Bearer " + token);
                    status = conn.getResponseCode();
                    InputStream in = status >= 400 ? conn.getErrorStream() : conn.getInputStream();
                    body = in == null ? "" : readAll(in);
                } catch (Exception e) {
                    status = 0;
                    body = String.valueOf(e.getMessage());
                } finally {
                    if (conn != null) conn.disconnect();
                }
                String js = "window.__androidHttpDone(" + JSONObject.quote(id) + "," + status + ","
                        + JSONObject.quote(body) + ")";
                webView.post(() -> webView.evaluateJavascript(js, null));
            });
        }
    }

    private static String readAll(InputStream in) throws java.io.IOException {
        try (InputStream s = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = s.read(buf)) != -1) out.write(buf, 0, n);
            return out.toString(StandardCharsets.UTF_8.name());
        }
    }

    // Android 12 and older.
    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        handleBack();
    }

    // Back closes the card search if it's open; otherwise it sends the app to the
    // background instead of closing it, so the match in progress isn't lost.
    private void handleBack() {
        webView.evaluateJavascript(
                "(function(){var d=document.getElementById('picker');"
                        + "if(d&&d.open){d.close();return true;}return false;})()",
                result -> {
                    if (!"true".equals(result)) moveTaskToBack(true);
                });
    }
}
