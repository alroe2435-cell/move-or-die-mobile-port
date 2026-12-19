package org.love2d.android.executable;

import android.app.Application;
import android.util.Log;

import com.posthog.android.PostHogAndroid;
import com.posthog.android.PostHogAndroidConfig;

public final class MonitoringApplication extends Application {
    private static final String TAG = "MoveOrDieMonitoring";
    private static final String POSTHOG_HOST = "https://us.i.posthog.com";

    @Override
    public void onCreate() {
        super.onCreate();

        String projectToken = BuildConfig.POSTHOG_PROJECT_TOKEN;
        if (projectToken != null && !projectToken.trim().isEmpty()) {
            try {
                PostHogAndroidConfig config = new PostHogAndroidConfig(projectToken, POSTHOG_HOST);
                config.getErrorTrackingConfig().setAutoCapture(true);
                PostHogAndroid.Companion.setup(this, config);
                Log.i(TAG, "PostHog Android error tracking initialized.");
            } catch (Throwable error) {
                // Monitoring must never prevent the game from starting.
                Log.e(TAG, "PostHog initialization failed; continuing without PostHog.", error);
            }
        } else if (BuildConfig.DEBUG) {
            Log.e(TAG, "POSTHOG_PROJECT_TOKEN is missing; PostHog events will not be sent.");
        }
    }
}
