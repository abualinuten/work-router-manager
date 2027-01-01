package com.abualinuten.workrouter;

import android.Manifest;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

import org.json.JSONArray;
import org.json.JSONObject;

/** تنبيهات الزبائن مع أزرارها (إعطاء وقت، تمديد، إطلاع). */
final class Notify {
    private Notify() {}

    static final String CHANNEL = "customers";

    static void ensureChannel(Context ctx) {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "تنبيهات الزبائن",
                    NotificationManager.IMPORTANCE_HIGH);
            ctx.getSystemService(NotificationManager.class).createNotificationChannel(ch);
        }
    }

    static void show(Context ctx, JSONObject n) throws Exception {
        if (Build.VERSION.SDK_INT >= 33 && ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        ensureChannel(ctx);
        int id = (n.optString("router") + n.optString("mac") + n.optString("type") + n.optString("title")).hashCode();

        Intent open = new Intent(ctx, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent openPi = PendingIntent.getActivity(ctx, id, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        NotificationCompat.Builder b = new NotificationCompat.Builder(ctx, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_notify_more)
                .setContentTitle(n.optString("title"))
                .setContentText(n.optString("text"))
                .setStyle(new NotificationCompat.BigTextStyle().bigText(n.optString("text")))
                .setContentIntent(openPi)
                .setAutoCancel(true)
                .setPriority(NotificationCompat.PRIORITY_HIGH);

        if (n.has("timeout")) b.setTimeoutAfter(n.optLong("timeout"));
        JSONArray acts = n.optJSONArray("actions");
        if (acts != null) {
            for (int i = 0; i < acts.length() && i < 3; i++) {
                JSONObject ac = acts.getJSONObject(i);
                Intent act = new Intent(ctx, ActionReceiver.class)
                        .putExtra("body", ac.getJSONObject("body").toString())
                        .putExtra("nid", id);
                PendingIntent actPi = PendingIntent.getBroadcast(ctx, id * 4 + i + 1, act,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                b.addAction(0, ac.optString("label"), actPi);
            }
        }
        NotificationManagerCompat.from(ctx).notify(id, b.build());
    }
}
