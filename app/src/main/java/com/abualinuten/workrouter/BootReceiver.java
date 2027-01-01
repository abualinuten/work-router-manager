package com.abualinuten.workrouter;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** بعد إعادة تشغيل الهاتف: يرجّع مراقبة الزبائن إذا كان راوتر المحل مُعدّاً. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) return;
        final PendingResult pr = goAsync();
        new Thread(() -> {
            try {
                if (Py.module(ctx).callAttr("shop_configured").toBoolean()) ShopService.start(ctx);
            } catch (Throwable ignored) {
            }
            pr.finish();
        }).start();
    }
}
