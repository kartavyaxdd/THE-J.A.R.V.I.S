import type { AssistantLaunchContext } from "./assistantNative";

export interface AssistantLaunchExecution {
  navigate: (route: string) => Promise<void> | void;
  executeAction: (action: string) => Promise<void>;
  startVoice: () => Promise<void>;
}

const handledLaunchIds = new Set<string>();
let launchQueue: Promise<void> = Promise.resolve();

function normalizedLaunchId(context: AssistantLaunchContext) {
  return (
    context.launchId
    || `${context.timestamp}:${context.route}:${context.reason}:${context.sharedText}:${context.assistantAction || ""}`
  );
}

export function buildAssistantLaunchRoute(context: AssistantLaunchContext) {
  const params = new URLSearchParams();
  if (context.sharedText) {
    params.set("shared", context.sharedText);
  }
  if (context.reason) {
    params.set("assistantReason", context.reason);
  }
  if (shouldAutoStartVoiceLaunch(context)) {
    params.set("assistantAutostart", "1");
  }
  const route = context.targetRoute || context.route || "/voice";
  return params.toString() ? `${route}?${params.toString()}` : route;
}

export function shouldAutoStartVoiceLaunch(context: AssistantLaunchContext) {
  const route = (context.targetRoute || context.route || "").toLowerCase();
  if (route !== "/voice") {
    return false;
  }
  const reason = (context.reason || context.source || "").toLowerCase();
  return (
    reason.includes("assist")
    || reason.includes("voice_command")
    || reason.includes("summon")
    || reason.includes("talk")
    || reason.includes("shortcut_talk")
    || reason.includes("tile")
  );
}

export async function runAssistantLaunch(context: AssistantLaunchContext, execution: AssistantLaunchExecution) {
  const launchId = normalizedLaunchId(context);
  if (handledLaunchIds.has(launchId)) {
    return false;
  }
  handledLaunchIds.add(launchId);

  launchQueue = launchQueue
    .catch(() => undefined)
    .then(async () => {
      await execution.navigate(buildAssistantLaunchRoute(context));
      if (context.assistantAction) {
        await execution.executeAction(context.assistantAction);
      }
      if (shouldAutoStartVoiceLaunch(context)) {
        await execution.startVoice();
      }
    });

  await launchQueue;
  return true;
}
