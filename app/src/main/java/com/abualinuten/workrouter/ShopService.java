package com.abualinuten.workrouter;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.DhcpInfo;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;

import androidx.core.app.NotificationCompat;

import org.json.JSONArray;
import org.json.JSONObject;

/** مراقبة زبائن المحل: يسأل راوتر المحل كل 15 ثانية (ونحن على واي فاي المحل فقط) وينبّه بالزبون الجديد
 *  وبانتهاء الوقت. لا يفصل أحداً: الإطلاع يكون بزر في التنبيه أو في التطبيق. */
public class ShopService extends Service {

    static final String CHANNEL = "shop_watch";
    static final int ID = 7001;
    private HandlerThread thread;
    private Handler h;
    private boolean running;

    /** بطريقة «زبون جديد / إنهاء» ما نحتاج مراقبة بالخلفية، فالخدمة ما تشتغل (الكود باقي لو رجعنا لها). */
    static final boolean ENABLED = false;

    static void start(Context ctx) {
        if (!ENABLED) return;
        try {
            Intent i = new Intent(ctx, ShopService.class);
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i);
            else ctx.startService(i);
        } catch (Throwable ignored) {
        }
    }

    /** اسم الواي فاي وعنوان البوابة. الاسم يحتاج إذن الموقع، وبدونه يأتي فارغاً. */
    static String[] wifi(Context ctx) {
        String ssid = "", gw = "";
        try {
            WifiManager wm = (WifiManager) ctx.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            WifiInfo wi = wm.getConnectionInfo();
            if (wi != null && wi.getSSID() != null) ssid = wi.getSSID();
            DhcpInfo d = wm.getDhcpInfo();
            if (d != null && d.gateway != 0) {
                int g = d.gateway;
                gw = (g & 0xff) + "." + ((g >> 8) & 0xff) + "." + ((g >> 16) & 0xff) + "." + ((g >> 24) & 0xff);
            }
        } catch (Throwable ignored) {
        }
        if (gw.isEmpty()) gw = gatewayFromRoutes(ctx);
        return new String[]{ssid, gw};
    }

    /** احتياط: عنوان الراوتر من جدول مسارات الواي فاي (بعض الهواتف ما تعطيه بالطريقة القديمة). */
    static String gatewayFromRoutes(Context ctx) {
        try {
            android.net.ConnectivityManager cm = ctx.getSystemService(android.net.ConnectivityManager.class);
            for (android.net.Network n : cm.getAllNetworks()) {
                android.net.NetworkCapabilities nc = cm.getNetworkCapabilities(n);
                if (nc == null || !nc.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI)) continue;
                android.net.LinkProperties lp = cm.getLinkProperties(n);
                if (lp == null) continue;
                for (android.net.RouteInfo ri : lp.getRoutes()) {
                    if (ri.isDefaultRoute() && ri.getGateway() instanceof java.net.Inet4Address) {
                        return ri.getGateway().getHostAddress();
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        return "";
    }

    static void pushWifi(Context ctx) {
        try {
            String[] w = wifi(ctx);
            com.chaquo.python.PyObject m = Py.module(ctx);
            try {
                String t = m.callAttr("shop_target").toString();
                if (!t.isEmpty()) Py.target = t;
            } catch (Throwable ignored) {
            }
            Py.bindToWifi(ctx);
            m.callAttr("set_wifi_info", w[0], w[1], Py.netSummary(ctx));
        } catch (Throwable ignored) {
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "مراقبة زبائن المحل",
                    NotificationManager.IMPORTANCE_MIN);
            getSystemService(NotificationManager.class).createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(this, ID, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification n = new NotificationCompat.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
                .setContentTitle("مدير راوتر العمل يراقب زبائن المحل")
                .setContentText("ينبّهك بالزبون الجديد وبانتهاء الوقت")
                .setContentIntent(pi)
                .setOngoing(true)
                .setPriority(NotificationCompat.PRIORITY_MIN)
                .build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(ID, n);
        }
        thread = new HandlerThread("shop");
        thread.start();
        h = new Handler(thread.getLooper());
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (!running) {
            running = true;
            h.post(this::tick);
        }
        return START_STICKY;
    }

    private void tick() {
        if (!running) return;
        boolean stop = false;
        try {
            if (Py.bindToWifi(this)) {
                pushWifi(this);
                String out = Py.module(this).callAttr("shop_poll").toString();
                JSONObject o = new JSONObject(out);
                stop = o.optBoolean("stop");
                JSONArray notes = o.optJSONArray("notes");
                if (notes != null) {
                    for (int i = 0; i < notes.length(); i++) {
                        Notify.show(this, notes.getJSONObject(i));
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        if (stop) {
            stopSelf();
            return;
        }
        h.postDelayed(this::tick, 15000);
    }

    @Override
    public void onDestroy() {
        running = false;
        if (thread != null) thread.quitSafely();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
