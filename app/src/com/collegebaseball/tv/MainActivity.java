package com.collegebaseball.tv;

import android.app.Activity;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.WindowManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.IOException;
import java.util.HashMap;

/** Full-screen window that runs player.html and passes it the remote's buttons. */
public class MainActivity extends Activity {
    // YouTube asks embedding apps to identify themselves with https://<app id>.
    private static final String HOST = "com.collegebaseball.tv";
    private WebView web;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        web = new WebView(this);
        web.setBackgroundColor(0xFF000000);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return HOST.equals(r.getUrl().getHost()) ? asset(r.getUrl().getPath()) : null;
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                // Never leave the player page (for example by a link inside a video).
                return r.isForMainFrame() && !HOST.equals(r.getUrl().getHost());
            }
        });
        setContentView(web);
        web.loadUrl("https://" + HOST + "/player.html");
    }

    /** Serves the files packed inside the app as if they were a small web site. */
    private WebResourceResponse asset(String path) {
        String type = path.endsWith(".js") ? "text/javascript" : path.endsWith(".css") ? "text/css" : "text/html";
        try {
            return new WebResourceResponse(type, "utf-8", getAssets().open(path.substring(1)));
        } catch (IOException e) {
            return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found",
                    new HashMap<String, String>(), null);
        }
    }

    private static String buttonName(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_DPAD_RIGHT:
            case KeyEvent.KEYCODE_MEDIA_NEXT: return "right";
            case KeyEvent.KEYCODE_DPAD_LEFT:
            case KeyEvent.KEYCODE_MEDIA_PREVIOUS: return "left";
            case KeyEvent.KEYCODE_DPAD_UP:
            case KeyEvent.KEYCODE_CHANNEL_UP: return "up";
            case KeyEvent.KEYCODE_DPAD_DOWN:
            case KeyEvent.KEYCODE_CHANNEL_DOWN: return "down";
            case KeyEvent.KEYCODE_DPAD_CENTER:
            case KeyEvent.KEYCODE_ENTER: return "ok";
            case KeyEvent.KEYCODE_MEDIA_PLAY:
            case KeyEvent.KEYCODE_MEDIA_PAUSE:
            case KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE: return "play";
            case KeyEvent.KEYCODE_GUIDE: return "guide";
            case KeyEvent.KEYCODE_INFO:
            case KeyEvent.KEYCODE_MENU: return "menu";
            case KeyEvent.KEYCODE_MEDIA_FAST_FORWARD: return "forward";
            case KeyEvent.KEYCODE_MEDIA_REWIND: return "rewind";
            default: return null;
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        String name = buttonName(e.getKeyCode());
        if (e.getKeyCode() == KeyEvent.KEYCODE_BACK) {
            // Back goes back one screen; from a full-screen game it leaves the app.
            if (e.getAction() == KeyEvent.ACTION_UP) {
                web.evaluateJavascript("!!(window.remote && remote('back'))", handled -> {
                    if (!"true".equals(handled)) finish();
                });
            }
            return true;
        }
        if (name == null) return super.dispatchKeyEvent(e);   // Home and volume work as usual
        // Holding a button repeats it, except the ones that open or pause something.
        boolean once = name.equals("ok") || name.equals("play") || name.equals("menu") || name.equals("guide");
        if (e.getAction() == KeyEvent.ACTION_DOWN && (!once || e.getRepeatCount() == 0)) {
            web.evaluateJavascript("window.remote && remote('" + name + "')", null);
        }
        return true;
    }

    @Override
    protected void onPause() {
        super.onPause();
        web.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onStop() {
        super.onStop();
        // Leaving the app ends it, so no game keeps playing or using data in the background.
        finish();
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
