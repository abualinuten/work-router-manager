package com.abualinuten.workrouter;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.util.TimeZone;

/** تشغيل بايثون وتجهيز الوحدة من أي مكان في التطبيق. */
final class Py {
    private Py() {}

    static synchronized PyObject module(Context ctx) {
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(ctx.getApplicationContext()));
        }
        PyObject m = Python.getInstance().getModule("shop_app");
        int off = TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 1000;
        m.callAttr("configure", ctx.getFilesDir().getAbsolutePath(), off);
        return m;
    }

    private static boolean tracking;

    /** العنوان اللي نريد نوصله (راوتر المحل)، حتى نختار شبكة الواي فاي اللي توصله. */
    static volatile String target = "";

    /** يجعل اتصالات التطبيق تمر عبر شبكة الواي فاي الصحيحة حتى لو كانت بلا إنترنت:
     *  يفضّل الشبكة اللي عنوان الهاتف بيها بنفس مجموعة عنوان الراوتر، ثم أي واي فاي بيها عنوان IPv4.
     *  وإذا لم يوجد واي فاي يلغي الربط القديم. */
    static boolean bindToWifi(Context ctx) {
        try {
            ConnectivityManager cm = ctx.getSystemService(ConnectivityManager.class);
            Network best = null;
            int score = -1;
            String pre = prefix(target);
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities c = cm.getNetworkCapabilities(n);
                if (c == null || !c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) continue;
                android.net.LinkProperties lp = cm.getLinkProperties(n);
                int sc = 0;
                if (lp != null) {
                    for (android.net.LinkAddress la : lp.getLinkAddresses()) {
                        if (la.getAddress() instanceof java.net.Inet4Address) {
                            sc = Math.max(sc, 1);
                            if (!pre.isEmpty() && la.getAddress().getHostAddress().startsWith(pre)) sc = 2;
                        }
                    }
                }
                if (sc > score) {
                    score = sc;
                    best = n;
                }
            }
            if (best != null) {
                cm.bindProcessToNetwork(best);
                return true;
            }
            cm.bindProcessToNetwork(null);
        } catch (Throwable ignored) {
        }
        return false;
    }

    private static String prefix(String ip) {
        if (ip == null) return "";
        int i = ip.lastIndexOf('.');
        return i > 0 && ip.matches("[0-9.]+") ? ip.substring(0, i + 1) : "";
    }

    /** وصف قصير لشبكات الهاتف (للفحص): نوعها، اسم الواجهة، عناوينها، وأي وحدة مربوط بيها التطبيق. */
    static String netSummary(Context ctx) {
        StringBuilder sb = new StringBuilder();
        try {
            ConnectivityManager cm = ctx.getSystemService(ConnectivityManager.class);
            Network bound = cm.getBoundNetworkForProcess();
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities c = cm.getNetworkCapabilities(n);
                android.net.LinkProperties lp = cm.getLinkProperties(n);
                String t = c == null ? "?" : c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ? "واي فاي"
                        : c.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) ? "بيانات"
                        : c.hasTransport(NetworkCapabilities.TRANSPORT_VPN) ? "VPN" : "أخرى";
                sb.append(n.equals(bound) ? "▶ " : "• ").append(t);
                if (lp != null) {
                    sb.append(" ").append(lp.getInterfaceName());
                    for (android.net.LinkAddress la : lp.getLinkAddresses()) {
                        if (la.getAddress() instanceof java.net.Inet4Address) sb.append(" ").append(la.toString());
                    }
                }
                if (c != null && c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) sb.append(" (نت)");
                sb.append("\n");
            }
            if (bound == null) sb.append("التطبيق غير مربوط بشبكة\n");
        } catch (Throwable e) {
            sb.append("تعذّر الفحص: ").append(e);
        }
        return sb.toString().trim();
    }

    /** متابعة تغيّر الواي فاي (انقطاع، تبديل شبكة، رجوع) وإعادة الربط تلقائياً. */
    static synchronized void trackWifi(Context ctx) {
        if (tracking) return;
        tracking = true;
        try {
            final ConnectivityManager cm = ctx.getApplicationContext().getSystemService(ConnectivityManager.class);
            NetworkRequest req = new NetworkRequest.Builder()
                    .addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build();
            cm.registerNetworkCallback(req, new ConnectivityManager.NetworkCallback() {
                @Override
                public void onAvailable(Network n) {
                    cm.bindProcessToNetwork(n);
                }

                @Override
                public void onLost(Network n) {
                    if (n.equals(cm.getBoundNetworkForProcess())) {
                        cm.bindProcessToNetwork(null);
                    }
                }
            });
        } catch (Throwable ignored) {
        }
    }
}
