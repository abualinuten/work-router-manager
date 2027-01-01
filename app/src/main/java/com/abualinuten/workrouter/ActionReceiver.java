package com.abualinuten.workrouter;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import androidx.core.app.NotificationManagerCompat;

import org.json.JSONObject;

/** ينفّذ أزرار التنبيه (إعطاء وقت، تمديد، إطلاع). */
public class ActionReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        final String body = intent.getStringExtra("body");
        final int nid = intent.getIntExtra("nid", 0);
        final PendingResult pr = goAsync();
        new Thread(() -> {
            String msg;
            try {
                Py.bindToWifi(ctx);
                msg = Py.module(ctx).callAttr("action_json", body).toString();
            } catch (Throwable t) {
                msg = "خطأ: " + t.getMessage();
            }
            try {
                NotificationManagerCompat.from(ctx).cancel(nid);
                JSONObject n = new JSONObject();
                n.put("type", "result");
                n.put("title", (msg.startsWith("خطأ") ? "⚠️ " : "✅ ") + msg);
                n.put("text", "يمكنك فتح التطبيق للتأكد.");
                n.put("timeout", 6000);   // يختفي وحده
                Notify.show(ctx, n);
            } catch (Throwable ignored) {
            }
            pr.finish();
        }).start();
    }
}
