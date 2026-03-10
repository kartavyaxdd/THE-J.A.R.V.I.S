import { useEffect } from "react";
import { App as CapacitorApp } from "@capacitor/app";
import { Capacitor } from "@capacitor/core";
import { RouterProvider } from "react-router";
import { router } from "./routes";
import { AuthGate } from "./components/jarvis/AuthGate";
import { GOOGLE_MOBILE_REDIRECT_URI, jarvisApi, normalizeError } from "./lib/jarvis";
import { recordMissionEvent } from "./lib/missionFeed";

export default function App() {
  useEffect(() => {
    if (!Capacitor.isNativePlatform()) {
      return;
    }

    async function handleDeepLink(url: string) {
      try {
        const parsed = new URL(url);
        if (parsed.protocol !== "jarvisnewfrontend:" || parsed.host !== "oauth") {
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
