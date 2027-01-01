package com.abualinuten.workrouter;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.ViewGroup;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.regex.Pattern;

/** يفتح صفحة الراوتر الحقيقية: المستخدم يسجّل دخول بيها بنفسه، ولما تنجح (الصفحة تبدأ تطلب بيانات بجلسة stok)
 *  ناخذ الباسورد اللي كتبه ونرجعه للتطبيق. ما نجرّب أي باسورد وحدنا، فما تنحسب محاولات فاشلة زيادة. */
public class RouterLoginActivity extends Activity {

    static final String EXTRA_URL = "url";
    static final String EXTRA_PROXY = "proxy";
    static final String EXTRA_PASSWORD = "password";
    private static final Pattern STOK = Pattern.compile(";stok=[0-9A-Za-z]{6,}/");

    private final Handler ui = new Handler(Looper.getMainLooper());
    private volatile String lastPwd = "";
    private volatile boolean done;
    private WebView web;
    private final java.util.ArrayList<String> tries = new java.util.ArrayList<>();
    private int tryIdx;
    private LinearLayout fail;
    private TextView failTxt;
    private EditText addr;

    private static final String HOOK =
            "(function(){if(window.__rlHook)return;window.__rlHook=1;" +
            "function grab(e){var t=e&&e.target;if(t&&t.tagName==='INPUT'&&String(t.type).toLowerCase()==='password'&&t.value)" +
            "{try{RL.seen(t.value)}catch(x){}}}" +
            "document.addEventListener('input',grab,true);document.addEventListener('change',grab,true);" +
            "document.addEventListener('keyup',grab,true);" +
            "document.addEventListener('click',function(){var a=document.querySelectorAll('input[type=password]');" +
            "for(var i=0;i<a.length;i++){if(a[i].value){try{RL.seen(a[i].value)}catch(x){}}}},true);})();";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Py.bindToWifi(this);
        String url = getIntent().getStringExtra(EXTRA_URL);
        // عناوين نجرّبها بالترتيب: الوسيط داخل التطبيق (يمر عبر الواي فاي دائماً)، المحفوظ، البوابة، اسم TP-Link المحلي
        addTry(getIntent().getStringExtra(EXTRA_PROXY));
        addTry(url);
        String[] w = ShopService.wifi(this);
        if (w[1] != null && !w[1].isEmpty()) addTry("http://" + w[1] + "/");
        addTry("http://tplinkwifi.net/");
        addTry("http://192.168.0.1/");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        LinearLayout bar = new LinearLayout(this);
        bar.setBackgroundColor(Color.parseColor("#1E7A4A"));
        bar.setPadding(24, 18, 24, 18);
        TextView t = new TextView(this);
        t.setTextColor(Color.WHITE);
        t.setTextSize(14);
        t.setText("سجّل دخول بصفحة الراوتر بباسوردها. أول ما ينجح الدخول، التطبيق ياخذ الباسورد ويرجع وحده.");
        bar.addView(t, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Button reload = new Button(this);
        reload.setText("تحديث");
        reload.setOnClickListener(v -> {
            fail.setVisibility(android.view.View.GONE);
            tryIdx = 0;
            open(tries.get(0));
        });
        bar.addView(reload);
                Button close = new Button(this);
        close.setText("إلغاء");
        close.setOnClickListener(v -> finish());
        bar.addView(close);
        root.addView(bar);

        fail = new LinearLayout(this);
        fail.setOrientation(LinearLayout.VERTICAL);
        fail.setPadding(32, 24, 32, 24);
        failTxt = new TextView(this);
        failTxt.setTextSize(15);
        fail.addView(failTxt);
        addr = new EditText(this);
        addr.setHint("عنوان صفحة الراوتر، مثل 192.168.0.1");
        addr.setSingleLine(true);
        addr.setInputType(android.text.InputType.TYPE_TEXT_VARIATION_URI);
        fail.addView(addr);
        Button go = new Button(this);
        go.setText("افتح");
        go.setOnClickListener(v -> {
            String a = addr.getText().toString().trim();
            if (a.isEmpty()) return;
            if (!a.startsWith("http")) a = "http://" + a;
            if (!a.endsWith("/")) a = a + "/";
            fail.setVisibility(android.view.View.GONE);
            open(a);
        });
        fail.addView(go);
        fail.setVisibility(android.view.View.GONE);
        root.addView(fail);

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setSavePassword(false);
        web.addJavascriptInterface(new Bridge(), "RL");
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView v, String u) {
                v.evaluateJavascript(HOOK, null);
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (!r.isForMainFrame() || done) return;
                tryIdx++;
                if (tryIdx < tries.size()) {
                    open(tries.get(tryIdx));
                } else {
                    failTxt.setText("ما انفتحت صفحة الراوتر (" + e.getDescription() + ").\n"
                            + "تأكد إن الهاتف متصل بواي فاي المحل، واكتب العنوان اللي تفتحه بالحاسبة:");
                    fail.setVisibility(android.view.View.VISIBLE);
                }
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                // نراقب فقط: طلب بجلسة stok غير فارغة يعني الدخول نجح
                if (!done && STOK.matcher(r.getUrl().toString()).find()) {
                    succeeded();
                }
                return null;
            }
        });
        root.addView(web, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(root);
        tryIdx = 0;
        open(tries.get(0));
        // صفحات الراوتر الحديثة تبني خانة الباسورد بعد التحميل
        ui.postDelayed(new Runnable() {
            @Override
            public void run() {
                if (done || web == null) return;
                web.evaluateJavascript(HOOK, null);
                ui.postDelayed(this, 1500);
            }
        }, 1500);
    }

    private void addTry(String u) {
        if (u == null) return;
        u = u.trim();
        if (u.isEmpty() || u.equals("http:///") || tries.contains(u)) return;
        tries.add(u);
    }

    private void open(String u) {
        Py.bindToWifi(this);        // صفحة الراوتر لازم تروح عبر الواي فاي، مو بيانات الهاتف
        if (web != null) web.loadUrl(u);
    }

    class Bridge {
        @JavascriptInterface
        public void seen(String p) {
            if (!done && p != null && !p.isEmpty() && p.length() <= 128) lastPwd = p;
        }
    }

    private synchronized void succeeded() {
        if (done) return;
        final String p = lastPwd;
        if (p.isEmpty()) return;
        done = true;
        ui.post(() -> {
            setResult(RESULT_OK, new Intent().putExtra(EXTRA_PASSWORD, p));
            finish();
        });
    }

    @Override
    protected void onDestroy() {
        done = true;
        new Thread(() -> {
            try {
                Py.module(getApplicationContext()).callAttr("router_proxy_stop");
            } catch (Throwable ignored) {
            }
        }).start();
        if (web != null) {
            web.stopLoading();
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
