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

    /** يجعل اتصالات التطبيق تمر عبر الواي فاي حتى لو كانت الشبكة بلا إنترنت.
     *  وإذا لم يوجد واي فاي يلغي الربط القديم، حتى لا يبقى التطبيق مربوطاً بشبكة انتهت. */
    static boolean bindToWifi(Context ctx) {
        try {
            ConnectivityManager cm = ctx.getSystemService(ConnectivityManager.class);
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities c = cm.getNetworkCapabilities(n);
                if (c != null && c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) {
                    cm.bindProcessToNetwork(n);
                    return true;
                }
            }
            cm.bindProcessToNetwork(null);
        } catch (Throwable ignored) {
        }
        return false;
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
