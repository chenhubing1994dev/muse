package dev.muse.immortal;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.nio.charset.StandardCharsets;

public class MainActivity extends Activity {
    private static final boolean FASCON_LOADED;
    private static final String FASCON_LOAD_ERROR;

    static {
        boolean loaded = false;
        String err = "";
        try {
            System.loadLibrary("muse_fascon_core");
            loaded = true;
        } catch (Throwable t) {
            err = t.getClass().getSimpleName() + ": " + String.valueOf(t.getMessage());
        }
        FASCON_LOADED = loaded;
        FASCON_LOAD_ERROR = err;
    }

    private static native int nativeFasconAbiVersion();
    private static native String nativeFasconSha3Hex(byte[] input);
    private static native String nativeFasconSelfTestJson();

    private static final class FasconJsBridge {
        @JavascriptInterface
        public boolean isAvailable() {
            return FASCON_LOADED;
        }

        @JavascriptInterface
        public int getAbiVersion() {
            return FASCON_LOADED ? nativeFasconAbiVersion() : 0;
        }

        @JavascriptInterface
        public String sha3Hex(String text) {
            if (!FASCON_LOADED || text == null) {
                return "";
            }
            return nativeFasconSha3Hex(text.getBytes(StandardCharsets.UTF_8));
        }

        @JavascriptInterface
        public String runSelfTestJson() {
            if (!FASCON_LOADED) {
                return "{\"ok\":false,\"error\":\"" + FASCON_LOAD_ERROR.replace("\"", "'") + "\"}";
            }
            return nativeFasconSelfTestJson();
        }

        @JavascriptInterface
        public String getLoadError() {
            return FASCON_LOAD_ERROR;
        }
    }

    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Window window = getWindow();
        window.setStatusBarColor(Color.parseColor("#0f1419"));
        window.setNavigationBarColor(Color.parseColor("#0f1419"));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#0f1419"));
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowFileAccessFromFileURLs(true);
        settings.setAllowUniversalAccessFromFileURLs(true);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);

        webView.addJavascriptInterface(new FasconJsBridge(), "MuseFasconNative");
        webView.setWebViewClient(new WebViewClient());
        setContentView(webView);
        webView.loadUrl("file:///android_asset/index.html");
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
