import { useEffect } from "react";
import { App as CapacitorApp } from "@capacitor/app";
import { Capacitor } from "@capacitor/core";
import { RouterProvider } from "react-router";
import { router } from "./routes";
import { AuthGate } from "./components/jarvis/AuthGate";
import { GOOGLE_MOBILE_REDIRECT_URI, getApiBaseUrl, getJarvisDeviceId, jarvisApi, normalizeError } from "./lib/jarvis";
import { recordMissionEvent } from "./lib/missionFeed";
import {
  addPhoneCompanionListener,
  clearPendingPhoneCompanionEvent,
  getPendingPhoneCompanionEvent,
  startPhoneCompanionMonitoring,
} from "./lib/phoneCompanionNative";
import {
  addAssistantListener,
  consumePendingAssistantLaunchContext,
  configureAssistantNative,
  executeAssistantAction,
  type AssistantLaunchContext,
  isAssistantNativeAvailable,
  startAssistant,
  startAssistantVoiceSession,
} from "./lib/assistantNative";
import { runAssistantLaunch } from "./lib/assistantLaunchCoordinator";

export default function App() {
  async function applyAssistantLaunch(context: AssistantLaunchContext) {
    await runAssistantLaunch(context, {
      navigate: (route) => router.navigate(route),
      executeAction: async (action) => {
        await executeAssistantAction(action);
      },
      startVoice: async () => {
        const snapshot = await configureAssistantNative(getApiBaseUrl(), getJarvisDeviceId(), "Jarvis Android Frontend");
        if (snapshot.configured) {
          await startAssistant();
        }
        await startAssistantVoiceSession();
      },
    });
  }

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) {
      return;
    }

    async function handleDeepLink(url: string) {
      try {
        const parsed = new URL(url);
        if (parsed.protocol !== "jarvisnewfrontend:") {
          return;
        }

        if (parsed.host === "assistant") {
          await applyAssistantLaunch({
            launchId: `deeplink:${Date.now()}:${parsed.pathname || "/voice"}`,
            route: parsed.pathname || "/voice",
            targetRoute: parsed.pathname || "/voice",
            reason: parsed.searchParams.get("reason") || "assistant",
            source: "deep_link",
            sharedText: parsed.searchParams.get("shared") || "",
            assistantAction: parsed.searchParams.get("assistantAction") || "",
            deliveryState: "direct",
            timestamp: Date.now(),
          });
          return;
        }

        if (parsed.host !== "oauth") {
          return;
        }

        const code = parsed.searchParams.get("code");
        const error = parsed.searchParams.get("error");
        const status = parsed.searchParams.get("status");
        const resultMessage = parsed.searchParams.get("message") || "";
        if (!code && !error && !status) {
          return;
        }

        if (status) {
          const ok = status === "success";
          const statusMessage =
            resultMessage || (ok ? "Google authentication completed." : "Google authentication failed.");
          window.dispatchEvent(
            new CustomEvent("jarvis:google-auth-result", {
              detail: { ok, message: statusMessage, error: ok ? "" : statusMessage },
            }),
          );
          recordMissionEvent({
            category: "integration",
            status: ok ? "success" : "error",
            title: ok ? "Google re-auth completed" : "Google re-auth failed",
            description: statusMessage,
            source: "google-oauth",
          });
          void router.navigate("/integrations");
          return;
        }

        if (error) {
          const errorMessage = `Google auth returned: ${error}`;
          window.dispatchEvent(new CustomEvent("jarvis:google-auth-result", { detail: { ok: false, message: errorMessage } }));
          recordMissionEvent({
            category: "integration",
            status: "error",
            title: "Google re-auth failed",
            description: errorMessage,
            source: "google-oauth",
          });
          void router.navigate("/integrations");
          return;
        }

        const result = await jarvisApi.googleAuthCallback(code, GOOGLE_MOBILE_REDIRECT_URI);
        const message = result.message || "Google tokens updated.";
        window.dispatchEvent(
          new CustomEvent("jarvis:google-auth-result", {
            detail: { ok: !result.error, message, error: result.error || "" },
          }),
        );
        recordMissionEvent({
          category: "integration",
          status: result.error ? "error" : "success",
          title: result.error ? "Google re-auth failed" : "Google re-auth completed",
          description: result.error || message,
          source: "google-oauth",
        });
        void router.navigate("/integrations");
      } catch (deepLinkError) {
        const message = normalizeError(deepLinkError);
        window.dispatchEvent(new CustomEvent("jarvis:google-auth-result", { detail: { ok: false, message } }));
        recordMissionEvent({
          category: "integration",
          status: "error",
          title: "Google auth deep link failed",
          description: message,
          source: "google-oauth",
        });
        void router.navigate("/integrations");
      }
    }

    void CapacitorApp.getLaunchUrl().then((launch) => {
      if (launch?.url) {
        void handleDeepLink(launch.url);
      }
    });

    const listener = CapacitorApp.addListener("appUrlOpen", (event) => {
      void handleDeepLink(event.url);
    });

    return () => {
      void listener.then((subscription) => subscription.remove());
    };
  }, []);

  useEffect(() => {
    if (!isAssistantNativeAvailable()) {
      return;
    }

    let disposed = false;
    const subscriptions: Array<{ remove: () => Promise<void> }> = [];
    let appStateListener: { remove: () => Promise<void> } | null = null;

    async function syncAssistantConfig() {
      const apiBaseUrl = getApiBaseUrl();
      const deviceId = getJarvisDeviceId();
      const snapshot = await configureAssistantNative(apiBaseUrl, deviceId, "Jarvis Android Frontend");
      if (snapshot.configured && snapshot.serviceActive) {
        await startAssistant();
      }
    }

    async function consumeAndApplyPendingLaunchContext() {
      const launchContext = await consumePendingAssistantLaunchContext();
      if (!launchContext || disposed) {
        return;
      }
      await applyAssistantLaunch(launchContext);
    }

    void syncAssistantConfig();
    void consumeAndApplyPendingLaunchContext();
    void CapacitorApp.addListener("appStateChange", (state) => {
      if (disposed || !state.isActive) {
        return;
      }
      void syncAssistantConfig();
      void consumeAndApplyPendingLaunchContext();
    }).then((subscription) => {
      appStateListener = subscription;
    });

    const onConfigChanged = () => {
      void syncAssistantConfig();
    };
    window.addEventListener("jarvis:config-changed", onConfigChanged);

    void addAssistantListener("launch_context", () => {
      if (disposed) {
        return;
      }
      void consumeAndApplyPendingLaunchContext();
    }).then((subscription) => {
      if (subscription) {
        subscriptions.push(subscription);
      }
    });

    return () => {
      disposed = true;
      window.removeEventListener("jarvis:config-changed", onConfigChanged);
      if (appStateListener) {
        void appStateListener.remove();
      }
      subscriptions.forEach((subscription) => {
        void subscription.remove();
      });
    };
  }, []);

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) {
      return;
    }

    let disposed = false;
    const subscriptions: Array<{ remove: () => Promise<void> }> = [];

    async function navigateToCompanion(reason: string) {
      if (disposed) {
        return;
      }
      recordMissionEvent({
        category: "voice",
        status: "active",
        title: "Real call companion event",
        description: reason,
        source: "android-companion",
      });
      await router.navigate("/companion");
    }

    async function setupCompanionBridge() {
      try {
        const monitoring = await startPhoneCompanionMonitoring();
        if (monitoring.event && monitoring.event.state !== "ended") {
          await navigateToCompanion(`Pending native call event: ${monitoring.event.state}`);
        } else {
          const pending = await getPendingPhoneCompanionEvent();
          if (pending && pending.state !== "ended") {
            await clearPendingPhoneCompanionEvent();
            await navigateToCompanion(`Pending native call event: ${pending.state}`);
          }
        }

        const ringing = await addPhoneCompanionListener("call_ringing", async (event) => {
          const provider = String(event?.provider || "cellular");
          const providerLabel = provider === "whatsapp" ? "WhatsApp" : "phone";
          await navigateToCompanion(`Incoming ${providerLabel} call detected: ${String(event?.callerLabel || "Unknown caller")}`);
        });
        const started = await addPhoneCompanionListener("call_started", async (event) => {
          const provider = String(event?.provider || "cellular");
          await navigateToCompanion(provider === "whatsapp" ? "Active WhatsApp call detected" : "Active phone call detected");
        });

        if (ringing) {
          subscriptions.push(ringing);
        }
        if (started) {
          subscriptions.push(started);
        }
      } catch (error) {
        recordMissionEvent({
          category: "voice",
          status: "error",
          title: "Companion bridge failed",
          description: normalizeError(error),
          source: "android-companion",
        });
      }
    }

    void setupCompanionBridge();

    return () => {
      disposed = true;
      subscriptions.forEach((subscription) => {
        void subscription.remove();
      });
    };
  }, []);

  return (
    <AuthGate>
      <RouterProvider
        router={router}
        fallbackElement={
          <div className="h-screen w-screen bg-[#0a0a0f] flex items-center justify-center px-6 text-center">
            <div>
              <div className="text-white">Loading J.A.R.V.I.S...</div>
              <div className="text-[12px] text-[#6b6b80] mt-2">Preparing mission control</div>
            </div>
          </div>
        }
      />
    </AuthGate>
  );
}
