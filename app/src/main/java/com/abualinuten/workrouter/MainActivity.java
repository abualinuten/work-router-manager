package com.abualinuten.workrouter;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;

public class MainActivity extends Activity {

    private WebView web;
    private final Handler ui = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        TextView loading = new TextView(this);
        loading.setText("جارٍ التشغيل…");
        loading.setTextSize(20);
        loading.setGravity(Gravity.CENTER);
        setContentView(loading);

        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        Notify.ensureChannel(this);
        Py.bindToWifi(this);
        Py.trackWifi(this);

        new Thread(() -> {
            String url;
            try {
                url = Py.module(this).callAttr("start").toString();
            } catch (Throwable t) {
                final String msg = "تعذّر التشغيل:\n" + t;
                ui.post(() -> loading.setText(msg));
                return;
            }
            ShopService.pushWifi(this);
            final String u = url;
            ui.post(() -> showWeb(u));
            try {
                if (Py.module(this).callAttr("shop_configured").toBoolean()) {
                    ui.post(() -> ShopService.start(MainActivity.this));
                }
            } catch (Throwable ignored) {
            }
        }).start();
    }

    private void showWeb(String url) {
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        int z = Math.round(getResources().getConfiguration().fontScale * 100);
        s.setTextZoom(Math.max(85, Math.min(z, 115)));
        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new Bridge(), "Android");
        setContentView(web);
        web.loadUrl(url);
    }

    /** جسر بين الصفحة والتطبيق. */
    class Bridge {
        @JavascriptInterface
        public boolean isNight() {
            return (getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                    == android.content.res.Configuration.UI_MODE_NIGHT_YES;
        }

        /** اسم الواي فاي الحالي وعنوان البوابة (لإعداد راوتر المحل). */
        @JavascriptInterface
        public String wifiInfo() {
            String[] w = ShopService.wifi(MainActivity.this);
            new Thread(() -> ShopService.pushWifi(MainActivity.this)).start();
            String s = w[0] == null ? "" : w[0].replace("\"", "");
            if (s.equals("<unknown ssid>")) s = "";
            try {
                return new org.json.JSONObject().put("ssid", s).put("gw", w[1]).toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        /** إذن الموقع: أندرويد لا يعطي اسم الواي فاي بدونه. */
        @JavascriptInterface
        public void askLocation() {
            ui.post(() -> {
                if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                            Manifest.permission.ACCESS_COARSE_LOCATION}, 7);
                }
            });
        }

        /** فتح صفحة الراوتر الحقيقية للدخول بيها، والتطبيق ياخذ الباسورد بعد نجاح الدخول. */
        @JavascriptInterface
        public void routerLogin(String gw) {
            final String g = gw == null ? "" : gw.replaceAll("[^0-9.]", "");
            new Thread(() -> {
                String px = "";
                try {
                    if (!g.isEmpty()) Py.target = g;
                    ShopService.pushWifi(MainActivity.this);
                    px = Py.module(MainActivity.this).callAttr("router_proxy", g).toString();
                } catch (Throwable ignored) {
                }
                Intent i = new Intent(MainActivity.this, RouterLoginActivity.class)
                        .putExtra(RouterLoginActivity.EXTRA_PROXY, px)
                        .putExtra(RouterLoginActivity.EXTRA_URL, "http://" + (g.isEmpty() ? "192.168.0.1" : g) + "/");
                ui.post(() -> startActivityForResult(i, 51));
            }).start();
        }

        /** تشغيل مراقبة الزبائن بعد الإعداد. */
        @JavascriptInterface
        public void startShop() {
            ui.post(() -> ShopService.start(MainActivity.this));
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != 51 || web == null) return;
        String p = (res == RESULT_OK && data != null) ? data.getStringExtra(RouterLoginActivity.EXTRA_PASSWORD) : null;
        String js = p == null ? "null" : org.json.JSONObject.quote(p);
        web.evaluateJavascript("window.onRouterLogin&&onRouterLogin(" + js + ")", null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        Py.bindToWifi(this);
        new Thread(() -> ShopService.pushWifi(this)).start();
        if (web != null) web.evaluateJavascript("window.onAppResume&&onAppResume()", null);
    }

    @Override
    public void onBackPressed() {
        if (web == null) {
            super.onBackPressed();
            return;
        }
        web.evaluateJavascript("window.onBack?onBack():false", v -> {
            if (!"true".equals(v)) MainActivity.super.onBackPressed();
        });
    }
}
