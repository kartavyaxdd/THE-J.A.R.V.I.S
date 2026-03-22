package com.jarvis.newfrontend;

import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

public class AssistantOverlayService extends Service {
    public static final String ACTION_SHOW_OVERLAY = "com.jarvis.newfrontend.SHOW_ASSISTANT_OVERLAY";
    public static final String ACTION_HIDE_OVERLAY = "com.jarvis.newfrontend.HIDE_ASSISTANT_OVERLAY";
    public static final String ACTION_TALK = "com.jarvis.newfrontend.OVERLAY_TALK";
    public static final String ACTION_OPEN_CHAT = "com.jarvis.newfrontend.OVERLAY_OPEN_CHAT";
    public static final String ACTION_OPEN_DESKTOP = "com.jarvis.newfrontend.OVERLAY_OPEN_DESKTOP";
    public static final String ACTION_STOP = "com.jarvis.newfrontend.OVERLAY_STOP_ASSISTANT";

    private WindowManager windowManager;
    private WindowManager.LayoutParams layoutParams;
    private View overlayView;
    private TextView stateView;
    private TextView detailView;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final Runnable statusUpdater = new Runnable() {
        @Override
        public void run() {
            refreshOverlayText();
            if (overlayView != null) {
                mainHandler.postDelayed(this, 1000L);
            }
        }
    };

    public static void showOverlay(Context context) {
        Intent intent = new Intent(context, AssistantOverlayService.class);
        intent.setAction(ACTION_SHOW_OVERLAY);
        context.startService(intent);
    }

    public static void hideOverlay(Context context) {
        Intent intent = new Intent(context, AssistantOverlayService.class);
        intent.setAction(ACTION_HIDE_OVERLAY);
        context.startService(intent);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : ACTION_SHOW_OVERLAY;
        if (ACTION_HIDE_OVERLAY.equals(action)) {
            dismissOverlay();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (!canShowOverlay()) {
            AssistantActionBroker.launchRoute(this, "/settings", "overlay_permission_required", "");
            stopSelf();
            return START_NOT_STICKY;
        }

        AssistantRuntimeManager runtimeManager = AssistantRuntimeManager.getInstance(this);
        runtimeManager.startAssistant();

        if (ACTION_TALK.equals(action)) {
            dismissOverlay();
            runtimeManager.startVoiceSession();
            AssistantActionBroker.launchRoute(this, "/voice", "overlay_talk", "");
            return START_NOT_STICKY;
        }
        if (ACTION_OPEN_CHAT.equals(action)) {
            dismissOverlay();
            AssistantActionBroker.launchRoute(this, "/chat", "overlay_type", "");
            return START_NOT_STICKY;
        }
        if (ACTION_OPEN_DESKTOP.equals(action)) {
            dismissOverlay();
            AssistantActionBroker.launchRoute(this, "/desktop", "overlay_desktop", "");
            return START_NOT_STICKY;
        }
        if (ACTION_STOP.equals(action)) {
            dismissOverlay();
            runtimeManager.stopAssistant();
            JarvisAssistantForegroundService.startService(this, JarvisAssistantForegroundService.ACTION_STOP_SERVICE);
            return START_NOT_STICKY;
        }

        showOverlayInternal();
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        dismissOverlay();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private boolean canShowOverlay() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(this);
    }

    private void showOverlayInternal() {
        if (overlayView != null) {
            refreshOverlayText();
            return;
        }

        windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);
        if (windowManager == null) {
            return;
        }

        int type = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            : WindowManager.LayoutParams.TYPE_PHONE;

        layoutParams = new WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            type,
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                | WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT
        );
        layoutParams.gravity = Gravity.TOP | Gravity.END;
        layoutParams.x = dp(16);
        layoutParams.y = dp(112);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(14), dp(12), dp(14), dp(12));
        root.setElevation(dp(18));
        root.setBackground(buildPanelBackground());

        TextView eyebrow = new TextView(this);
        eyebrow.setText("J.A.R.V.I.S");
        eyebrow.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10);
        eyebrow.setTypeface(Typeface.DEFAULT_BOLD);
        eyebrow.setLetterSpacing(0.18f);
        eyebrow.setTextColor(0xFF8DE7FF);
        root.addView(eyebrow);

        stateView = new TextView(this);
        stateView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        stateView.setTypeface(Typeface.DEFAULT_BOLD);
        stateView.setTextColor(0xFFFFFFFF);
        stateView.setPadding(0, dp(4), 0, 0);
        root.addView(stateView);

        detailView = new TextView(this);
        detailView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        detailView.setTextColor(0xFFB9C2D8);
        detailView.setPadding(0, dp(4), 0, dp(10));
        root.addView(detailView);

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        actions.addView(buildActionButton("Talk", ACTION_TALK, 0x2200D4FF, 0xFF8DE7FF));
        actions.addView(buildActionButton("Type", ACTION_OPEN_CHAT, 0x14FFFFFF, 0xFFE2E8F3));
        actions.addView(buildActionButton("Desktop", ACTION_OPEN_DESKTOP, 0x14FFFFFF, 0xFFE2E8F3));
        actions.addView(buildActionButton("Stop", ACTION_STOP, 0x22FF4D6D, 0xFFFFB3C1));
        root.addView(actions);

        root.setOnTouchListener(new View.OnTouchListener() {
            private int initialX;
            private int initialY;
            private float initialTouchX;
            private float initialTouchY;

            @Override
            public boolean onTouch(View view, MotionEvent event) {
                if (layoutParams == null || windowManager == null) {
                    return false;
                }
                switch (event.getAction()) {
                    case MotionEvent.ACTION_DOWN:
                        initialX = layoutParams.x;
                        initialY = layoutParams.y;
                        initialTouchX = event.getRawX();
                        initialTouchY = event.getRawY();
                        return false;
                    case MotionEvent.ACTION_MOVE:
                        layoutParams.x = initialX - (int) (event.getRawX() - initialTouchX);
                        layoutParams.y = initialY + (int) (event.getRawY() - initialTouchY);
                        windowManager.updateViewLayout(view, layoutParams);
                        return true;
                    default:
                        return false;
                }
            }
        });

        overlayView = root;
        windowManager.addView(overlayView, layoutParams);
        AssistantStateStore.setOverlayVisible(this, true);
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(this);
        refreshOverlayText();
        mainHandler.removeCallbacks(statusUpdater);
        mainHandler.post(statusUpdater);
    }

    private TextView buildActionButton(String label, String action, int backgroundColor, int textColor) {
        TextView button = new TextView(this);
        button.setText(label);
        button.setTextColor(textColor);
        button.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        button.setTypeface(Typeface.DEFAULT_BOLD);
        button.setPadding(dp(10), dp(8), dp(10), dp(8));

        GradientDrawable background = new GradientDrawable();
        background.setColor(backgroundColor);
        background.setCornerRadius(dp(12));
        background.setStroke(dp(1), 0x22FFFFFF);
        button.setBackground(background);

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        params.setMargins(0, 0, dp(8), 0);
        button.setLayoutParams(params);
        button.setOnClickListener(view -> {
            Intent intent = new Intent(this, AssistantOverlayService.class);
            intent.setAction(action);
            startService(intent);
        });
        return button;
    }

    private GradientDrawable buildPanelBackground() {
        GradientDrawable background = new GradientDrawable(
            GradientDrawable.Orientation.TOP_BOTTOM,
            new int[] { 0xF01A2435, 0xF0121826 }
        );
        background.setCornerRadius(dp(22));
        background.setStroke(dp(1), 0x33FFFFFF);
        return background;
    }

    private void refreshOverlayText() {
        if (stateView == null || detailView == null) {
            return;
        }
        String state = AssistantStateStore.buildSnapshot(this).getString("state", "armed");
        String partial = AssistantStateStore.buildSnapshot(this).getString("partialTranscript", "");
        String reply = AssistantStateStore.buildSnapshot(this).getString("responseText", "");

        stateView.setText(readableState(state));
        if (!TextUtils.isEmpty(partial)) {
            detailView.setText(partial);
        } else if (!TextUtils.isEmpty(reply)) {
            detailView.setText(reply);
        } else {
            detailView.setText("Ready from anywhere on your phone.");
        }
    }

    private void dismissOverlay() {
        mainHandler.removeCallbacks(statusUpdater);
        if (windowManager != null && overlayView != null) {
            try {
                windowManager.removeView(overlayView);
            } catch (Exception ignored) {
            }
        }
        overlayView = null;
        stateView = null;
        detailView = null;
        AssistantStateStore.setOverlayVisible(this, false);
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(this);
    }

    private String readableState(String state) {
        if (TextUtils.isEmpty(state)) {
            return "Assistant ready";
        }
        switch (state) {
            case "connecting":
                return "Connecting";
            case "wake":
                return "Wake word";
            case "listening":
                return "Listening";
            case "processing":
            case "thinking_fast":
                return "Thinking";
            case "speaking":
                return "Speaking";
            case "acting":
                return "Acting";
            case "interrupted":
                return "Interrupted";
            case "error":
                return "Needs attention";
            case "armed":
                return "Assistant ready";
            default:
                return Character.toUpperCase(state.charAt(0)) + state.substring(1);
        }
    }

    private int dp(int value) {
        return Math.round(TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP,
            value,
            getResources().getDisplayMetrics()
        ));
    }
}
