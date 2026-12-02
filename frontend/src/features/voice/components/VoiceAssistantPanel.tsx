/**
 * Speak → see what was understood → confirm → it happens.
 *
 * The panel is a state machine with one rule that outranks every UX
 * consideration in it: **nothing mutates project data until the engineer has
 * seen the interpretation and pressed confirm.** Recording, transcription and
 * interpretation are all reversible and therefore automatic; the step after
 * them is not, and so it is manual, always, including when the system is
 * confident.
 *
 * Realtime is deliberately not re-implemented here. A confirmed update goes
 * through the ordinary backend services, which publish the ordinary events, so
 * every board already listening through `useRealtimeRefresh` updates itself.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import toast from "react-hot-toast";

import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { useVoiceCapture } from "../../../hooks/useVoiceCapture";
import api from "../../../services/api";
import { errorMessage } from "../../../utils/errorMessage";
import type {
  VoiceActionDraft,
  VoiceClarification,
  VoiceClientTiming,
  VoiceCommand,
} from "../../../types/voice";
import { TaskCandidatePicker } from "./TaskCandidatePicker";
import { ClarificationAnswer } from "./ClarificationAnswer";
import { ReportDocumentEditor } from "../../site-reports/components/ReportDocumentEditor";
import { useAuthStore } from "../../../app/store/auth.store";

type Phase = "idle" | "recording" | "processing" | "review" | "executing" | "done";

interface Props {
  projectId: string;
  /** Pre-selects a task when the panel is opened from one. */
  taskId?: string;
  /** Called after a confirmed command finishes, so a host page can refetch. */
  onExecuted?: (command: VoiceCommand) => void;
  /** Called once a recording has a transcript and structured interpretation. */
  onCommandReady?: (command: VoiceCommand) => void;
}

const HIGH_RISK = "HIGH";

const payloadOf = (draft: VoiceActionDraft) => draft.userEditedPayload ?? draft.extractedPayload;

const needsProgressCorrection = (draft: VoiceActionDraft) => {
  if (draft.actionType !== "UPDATE_TASK_PROGRESS" || !draft.targetSnapshot) return false;
  const payload = payloadOf(draft) || {};
  const proposed = Number(payload.progressPercentage);
  const current = Number(draft.targetSnapshot.progressPercentage);
  return Number.isFinite(proposed) && proposed < current && payload.correctionConfirmed !== true;
};

/** Human-readable field/value pairs for one interpreted action. */
const payloadEntries = (draft: VoiceActionDraft): Array<[string, string]> =>
  Object.entries(payloadOf(draft) || {})
    .filter(([, value]) => value !== null && value !== undefined && value !== "")
    .map(([key, value]) => [key, Array.isArray(value) ? value.join(", ") : String(value)]);

export const VoiceAssistantPanel = ({ projectId, taskId, onExecuted, onCommandReady }: Props) => {
  const { t, i18n } = useTranslation();
  const userId = useAuthStore(state => state.user?.id);
  const capture = useVoiceCapture({ language: i18n.language.startsWith("ar") ? "ar-PS" : "en-US" });

  const [phase, setPhase] = useState<Phase>("idle");
  const [replyText, setReplyText] = useState("");
  const [outputLanguage, setOutputLanguage] = useState<"ar" | "en">("en");
  const [replyBusy, setReplyBusy] = useState(false);
  const busyRef = useRef(false);
  const recordingKeyRef = useRef("");
  const storageKey = `constrix-voice:${userId || "anonymous"}:${projectId}:${taskId || ""}`;
  const [command, setCommand] = useState<VoiceCommand | null>(null);
  const [error, setError] = useState("");
  const [timing, setTiming] = useState<VoiceClientTiming>({});
  const [pendingSelection, setPendingSelection] = useState<Record<string, string>>({});
  const [acknowledged, setAcknowledged] = useState(false);
  const [retryable, setRetryable] = useState<{ blob: Blob; filename: string; seconds: number } | null>(null);

  const uploadRef = useRef<AbortController | null>(null);
  const startedAtRef = useRef(0);
  const selectionInFlightRef = useRef(new Set<string>());

  useEffect(() => () => uploadRef.current?.abort(), []);

  // Store only a pointer; authenticated server reads own the actual dialogue.
  useEffect(() => {
    let active = true;
    const id = sessionStorage.getItem(storageKey);
    if (id) {
      setReplyBusy(true);
      api.voice.getCommand(id).then(result => {
        if (!active) return;
        if (["CANCELLED", "EXECUTED", "PARTIALLY_EXECUTED"].includes(result.status)) {
          sessionStorage.removeItem(storageKey); return;
        }
        setCommand(result); setPhase("review");
        setOutputLanguage(result.providerMetadata?.outputLanguage || "en");
      }).catch(() => {
        if (active) { sessionStorage.removeItem(storageKey); setError(t("voiceAssistant.restoreFailed")); }
      }).finally(() => { if (active) setReplyBusy(false); });
    }
    return () => { active = false; };
  }, [storageKey]);

  useEffect(() => {
    if (command) sessionStorage.setItem(storageKey, command.id);
  }, [command, storageKey]);

  const drafts = useMemo(() => command?.actionDrafts ?? [], [command]);
  const clarifications = useMemo(() => command?.clarifications ?? [], [command]);
  const unresolved = drafts.filter((draft) => draft.missingFields.length > 0);
  const hasHighRisk = drafts.some(
    (draft) => draft.selectedForExecution && draft.riskLevel === HIGH_RISK,
  );
  const canConfirm =
    command?.status === "READY_FOR_CONFIRMATION" &&
    drafts.some((draft) => draft.selectedForExecution) &&
    unresolved.length === 0 &&
    !drafts.some((draft) => draft.selectedForExecution && needsProgressCorrection(draft)) &&
    (!hasHighRisk || acknowledged);

  const clarificationFor = useCallback(
    (draft: VoiceActionDraft): VoiceClarification | undefined =>
      clarifications.find(
        (item) =>
          item.voiceActionDraftId === draft.id &&
          item.expectedAnswerType === "TASK_SELECTION" &&
          !item.answerText,
      ),
    [clarifications],
  );
  /* Any other open question about the draft — an issue's resolution note, a
     status, a number — answered through `ClarificationAnswer`. */
  const otherClarificationFor = useCallback(
    (draft: VoiceActionDraft): VoiceClarification | undefined =>
      clarifications.find(
        (item) =>
          item.voiceActionDraftId === draft.id &&
          item.expectedAnswerType !== "TASK_SELECTION" &&
          !item.answerText,
      ),
    [clarifications],
  );

  const answerOther = useCallback(
    async (clarification: VoiceClarification, answer: string) => {
      if (!command || busyRef.current) return;
      busyRef.current = true; setReplyBusy(true);
      try {
        setCommand(await api.voice.answerClarification(command.id, clarification.id, answer));
      } catch (caught: unknown) {
        setError(errorMessage(caught, t("voiceAssistant.selectionFailed")));
      } finally {
        busyRef.current = false; setReplyBusy(false);
      }
    },
    [command, t],
  );

  const reset = useCallback(() => {
    uploadRef.current?.abort();
    setCommand(null);
    setError("");
    setTiming({});
    setPendingSelection({});
    setAcknowledged(false);
    setRetryable(null);
    setPhase("idle");
    setReplyText("");
    sessionStorage.removeItem(storageKey);
  }, [storageKey]);

  const send = useCallback(
    async (audio: Blob, filename: string, durationSeconds: number, captured: VoiceClientTiming) => {
      // A new recording invalidates any interpretation still in flight.
      uploadRef.current?.abort();
      const controller = new AbortController();
      uploadRef.current = controller;
      setPhase("processing");
      setError("");
      const uploadStarted = performance.now();
      setRetryable({ blob: audio, filename, seconds: durationSeconds });
      try {
        const result = await api.voice.createCommand(
          {
            projectId,
            taskId,
            conversationId: command?.id,
            outputLanguage,
            durationSeconds,
            // Derived from the recording itself, so a retry of the *same*
            // audio is deduplicated by the server rather than interpreted and
            // charged twice.
            idempotencyKey: recordingKeyRef.current,
            audio,
            filename,
          },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        if (result.status === "FAILED") {
          // The server stores a provider failure and answers 201 with the
          // failed command. This used to be treated as success: the saved
          // recording's retry was dropped and the review area showed nothing,
          // which is the "voice stopped responding, no console error" report.
          const supportId = result.providerMetadata?.supportLogId as string | undefined;
          setRetryable({ blob: audio, filename, seconds: durationSeconds });
          setError(
            `${result.errorDetail || t("voiceAssistant.processingFailed")}`
            + (supportId ? ` (${t("errors.supportId", { id: supportId })})` : ""),
          );
          setPhase(command ? "review" : "idle");
          return;
        }
        setCommand(result);
        onCommandReady?.(result);
        setRetryable(null);
        setTiming({
          ...captured,
          uploadAndProcessMs: Math.round(performance.now() - uploadStarted),
          totalMs: Math.round(performance.now() - startedAtRef.current),
        });
        setPhase("review");
      } catch (caught: unknown) {
        if (controller.signal.aborted) return;
        // Hold the audio so a network failure costs the engineer a tap, not
        // the whole spoken update.
        setRetryable({ blob: audio, filename, seconds: durationSeconds });
        setError(errorMessage(caught, t("voiceAssistant.processingFailed")));
        setPhase(command ? "review" : "idle");
      }
    },
    [command, onCommandReady, outputLanguage, projectId, t, taskId],
  );

  const onStart = useCallback(async () => {
    if (busyRef.current) return;
    setError("");
    setAcknowledged(false);
    recordingKeyRef.current = `web-${crypto.randomUUID()}`;
    startedAtRef.current = performance.now();
    await capture.start();
    setPhase("recording");
  }, [capture]);

  const onStop = useCallback(async () => {
    const result = await capture.stop();
    if (!result) {
      setError(t("voiceAssistant.nothingHeard"));
      setPhase("idle");
      return;
    }
    await send(result.audio, result.filename, result.durationSeconds, {
      micStartMs: result.timings.micStartMs,
      recordingMs: result.timings.recordingMs,
      firstPartialTranscriptMs: result.timings.firstPartialTranscriptMs,
    });
  }, [capture, send, t]);

  const onRetry = useCallback(() => {
    if (!retryable) return;
    startedAtRef.current = performance.now();
    void send(retryable.blob, retryable.filename, retryable.seconds, {});
  }, [retryable, send]);

  const chooseTask = useCallback(
    async (draft: VoiceActionDraft, selectedTaskId: string) => {
      if (!command) return;
      if (selectionInFlightRef.current.has(draft.id)) return;
      selectionInFlightRef.current.add(draft.id);
      setPendingSelection((current) => ({ ...current, [draft.id]: selectedTaskId }));
      const clarification = clarificationFor(draft);
      try {
        const updated = clarification
          ? await api.voice.answerClarification(command.id, clarification.id, selectedTaskId)
          : await api.voice.updateDraft(command.id, draft.id, {
              targetId: selectedTaskId,
              // A correction acknowledgement applies to the old target only.
              // The newly selected task is re-evaluated against its own live
              // progress before confirmation.
              payload: { ...(payloadOf(draft) || {}), correctionConfirmed: false },
              selectedForExecution: true,
              rowVersion: command.rowVersion,
            });
        setCommand(updated);
      } catch (caught: unknown) {
        setError(errorMessage(caught, t("voiceAssistant.selectionFailed")));
      } finally {
        selectionInFlightRef.current.delete(draft.id);
        setPendingSelection((current) => {
          const next = { ...current };
          delete next[draft.id];
          return next;
        });
      }
    },
    [clarificationFor, command, t],
  );

  const toggleDraft = useCallback(
    async (draft: VoiceActionDraft) => {
      if (!command) return;
      try {
        setCommand(
          await api.voice.updateDraft(command.id, draft.id, {
            targetId: draft.targetEntityId,
            payload: payloadOf(draft) || {},
            selectedForExecution: !draft.selectedForExecution,
            rowVersion: command.rowVersion,
          }),
        );
      } catch (caught: unknown) {
        setError(errorMessage(caught, t("voiceAssistant.updateFailed")));
      }
    },
    [command, t],
  );

  const confirmProgressCorrection = useCallback(
    async (draft: VoiceActionDraft) => {
      if (!command) return;
      try {
        setCommand(await api.voice.updateDraft(command.id, draft.id, {
          targetId: draft.targetEntityId,
          payload: { ...(payloadOf(draft) || {}), correctionConfirmed: true },
          selectedForExecution: true,
          rowVersion: command.rowVersion,
        }));
      } catch (caught: unknown) {
        setError(errorMessage(caught, t("voiceAssistant.updateFailed")));
      }
    },
    [command, t],
  );

  const confirm = useCallback(async () => {
    if (!command || busyRef.current) return;
    busyRef.current = true;
    setPhase("executing");
    setError("");
    try {
      const confirmed = await api.voice.confirm(command.id, {
        selectedDraftIds: command.actionDrafts
          .filter((draft) => draft.selectedForExecution)
          .map((draft) => draft.id),
        rowVersion: command.rowVersion,
        detailedConfirmation: hasHighRisk,
      });
      const executed = await api.voice.execute(confirmed.id, confirmed.rowVersion);
      setCommand(executed);

      // Never claim success the backend did not report. A partially executed
      // command has some actions rejected by validation or authorization, and
      // saying "saved" there is the single most damaging lie this screen could
      // tell an engineer who will not check. The success state is therefore
      // derived from the results, not from the request having returned 200.
      const results = executed.actionResults || [];
      const failures = results.filter((item) => !item.success);
      if (results.length > 0 && failures.length === 0) {
        setPhase("done");
        toast.success(t("voiceAssistant.applied", { count: results.length }));
      } else {
        setPhase("review");
        // The server's explanation, which names the rule that refused in the
        // engineer's own language; its English `message` is for the log.
        const message =
          failures[0]?.userMessage || t("voiceAssistant.notApplied");
        setError(message);
        toast.error(message);
      }
      onExecuted?.(executed);
    } catch (caught: unknown) {
      setError(errorMessage(caught, t("voiceAssistant.notApplied")));
      setPhase("review");
    } finally {
      busyRef.current = false;
    }
  }, [command, hasHighRisk, onExecuted, t]);

  const cancel = useCallback(async () => {
    if (command && ["READY_FOR_CONFIRMATION", "NEEDS_CLARIFICATION", "COMPLETED", "FAILED"].includes(command.status)) {
      // Cancel server-side too, so an abandoned command cannot be confirmed
      // later from another device.
      try { await api.voice.cancel(command.id); }
      catch (caught) { setError(errorMessage(caught, t("voiceAssistant.cancelFailed"))); return; }
    }
    capture.cancel();
    reset();
  }, [capture, command, reset]);

  const sendReply = async (text: string, action?: string) => {
    if (!command || busyRef.current || !text.trim()) return;
    busyRef.current = true; setReplyBusy(true); setError("");
    try {
      const result = await api.voice.reply(command.id, { text, action, outputLanguage,
        rowVersion: command.rowVersion, requestId: crypto.randomUUID() });
      setCommand(result); setReplyText(""); setPhase("review"); onCommandReady?.(result);
    } catch (caught) { setError(errorMessage(caught, t("voiceAssistant.processingFailed"))); }
    finally { busyRef.current = false; setReplyBusy(false); }
  };

  const saveObservation = async (openReport = false) => {
    if (!command || busyRef.current) return;
    busyRef.current = true; setReplyBusy(true); setError("");
    try {
      const saved = command.isSavedUpdate ? command : await api.voice.saveUpdate(command.id, {
        transcript: command.normalizedTranscript || command.rawTranscript || "",
        category: "GENERAL_OBSERVATION", rowVersion: command.rowVersion,
      });
      setCommand(saved); onCommandReady?.(saved);
      if (saved.status === "FAILED") throw new Error(saved.errorDetail || t("voiceAssistant.processingFailed"));
      if (openReport) {
        const report = await api.voice.createSiteReportDraft(saved.id, `report-${saved.id}`, outputLanguage, command.structuredResult?.reportDocument);
        window.location.assign(`/projects/${projectId}/site-reports?reportId=${report.id}&edit=1`);
      } else toast.success(t("voiceUpdates.saved"));
    } catch (caught) { setError(errorMessage(caught, t("voiceUpdates.reportFailed"))); }
    finally { busyRef.current = false; setReplyBusy(false); }
  };

  const latencyLine = useMemo(() => {
    const server = command?.providerMetadata?.latencyMs;
    const parts: string[] = [];
    if (timing.totalMs) parts.push(`${t("voiceAssistant.latencyTotal")} ${timing.totalMs}ms`);
    if (server?.transcription) parts.push(`${t("voiceAssistant.latencyTranscription")} ${server.transcription}ms`);
    if (server?.analysis) parts.push(`${t("voiceAssistant.latencyAnalysis")} ${server.analysis}ms`);
    return parts.join(" · ");
  }, [command, t, timing]);

  /* The server transcript is the only one shown once recording ends. The live
     preview comes from the browser's own recogniser, which hears one language
     at a time — it is set from the display language — so Arabic sentences
     carrying English terms come out garbled in it. It used to stay on screen as
     "the transcript" whenever the server's had not arrived (including after a
     failure), which is why the website seemed to understand only the UI
     language. The audio sent to the server is unaffected by any of this; the
     server transcribes mixed Arabic-English speech without a language hint. */
  const livePreview = capture.state === "recording" ? capture.previewTranscript : "";
  const transcript = command?.rawTranscript || livePreview;
  const stored = command?.structuredResult?.answer;
  const answer = stored?.text ? stored : undefined;
  const dialogueState = error ? "failed"
    : phase === "recording" ? "listening"
    : phase === "processing" ? "transcribingUnderstanding"
    : phase === "executing" ? "saving"
    : phase === "done" ? "completed"
    : phase === "review" && command?.clarifications.some((item) => !item.answeredAt) ? "clarificationRequired"
    : phase === "review" && command?.actionDrafts.length ? "awaitingConfirmation"
    : phase === "review" ? "draftReady"
    : "idle";

  return (
    <Card className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{t("voiceAssistant.title")}</h2>
          <p className="text-sm opacity-70">{t("voiceAssistant.subtitle")}</p>
        </div>
        {command?.detectedLanguage ? (
          <Badge variant="neutral">{command.detectedLanguage}</Badge>
        ) : null}
      </div>

      {!capture.supported ? (
        <p className="text-sm text-state-review">{t("voiceAssistant.browserUnsupported")}</p>
      ) : null}

      {(command?.providerMetadata?.messages?.length || 0) > 0 ? (
        <ol className="max-h-72 space-y-2 overflow-y-auto" aria-label={t("voiceAssistant.conversation")}>
          {command?.providerMetadata?.messages?.map(({ role: speaker, text }, index) => (
            <li key={index} className={`rounded-lg p-3 text-sm ${speaker === "user" ? "bg-primary/10" : "border"}`}>
              <span className="text-xs font-semibold">{t(`voiceAssistant.${speaker}`)}</span>
              <p className="whitespace-pre-wrap" dir="auto">{text}</p>
            </li>
          ))}
        </ol>
      ) : null}

      <label className="block text-sm">{t("voiceAssistant.reportLanguage")}
        <select className="ms-2 rounded-md border bg-background p-2" value={outputLanguage}
          disabled={replyBusy || phase === "processing" || phase === "executing"}
          onChange={event => setOutputLanguage(event.target.value as "ar" | "en")}>
          <option value="en">{t("siteReports.language_english")}</option>
          <option value="ar">{t("siteReports.language_arabic")}</option>
        </select>
      </label>
      <p className="text-xs opacity-70">{t("voiceAssistant.autoLanguage")}</p>

      <div className="flex items-center gap-2 text-sm" aria-live="polite">
        <span className="h-2 w-2 rounded-full bg-primary" aria-hidden />
        <span className="font-medium">{t(`voiceAssistant.states.${dialogueState}`)}</span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        {phase === "processing" ? (
          // Never a dead end while the server works: the engineer can always
          // walk away, and the recording stays available to retry.
          <Button variant="ghost" onClick={() => { uploadRef.current?.abort(); setPhase("idle"); }}>
            {t("voiceAssistant.cancel")}
          </Button>
        ) : null}
        {phase === "recording" ? (
          <>
            <Button variant="destructive" onClick={() => void onStop()}>
              {t("voiceAssistant.stop")}
            </Button>
            <Button variant="ghost" onClick={() => void cancel()}>
              {t("voiceAssistant.cancel")}
            </Button>
            <span
              className="inline-flex h-3 w-3 bg-state-overdue"
              style={{ transform: `scale(${1 + capture.level})` }}
              aria-hidden
            />
            <span className="text-sm tabular-nums" aria-live="polite">
              {`${String(Math.floor(capture.elapsedSeconds / 60)).padStart(2, "0")}:${String(
                capture.elapsedSeconds % 60,
              ).padStart(2, "0")}`}
            </span>
          </>
        ) : (
          <Button
            onClick={() => void onStart()}
            disabled={!capture.supported || replyBusy || phase === "processing" || phase === "executing"}
            isLoading={phase === "processing" || phase === "executing"}
          >
            {phase === "processing"
              ? t("voiceAssistant.understanding")
              : phase === "executing"
                ? t("voiceAssistant.applying")
                : t("voiceAssistant.speak")}
          </Button>
        )}
        {retryable ? (
          <Button variant="outline" onClick={onRetry} disabled={phase === "processing" || replyBusy}>
            {t("voiceAssistant.retrySend")}
          </Button>
        ) : null}
        {command ? (
          <Button variant="ghost" onClick={() => void cancel()} disabled={replyBusy}>
            {t("voiceAssistant.startOver")}
          </Button>
        ) : null}
      </div>

      {transcript ? (
        <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60">
          <p className="text-xs uppercase opacity-60">
            {command?.rawTranscript ? t("voiceAssistant.transcript") : t("voiceAssistant.livePreview")}
          </p>
          <p className="mt-1 text-sm" aria-live="polite">{transcript}</p>
        </div>
      ) : null}

      {error ? <p className="text-sm text-state-overdue" role="alert">{error}</p> : null}

      {command && !["CANCELLED", "EXECUTED", "PARTIALLY_EXECUTED"].includes(command.status) ? (
        <fieldset disabled={replyBusy || phase === "processing" || phase === "executing" || phase === "recording"} className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {(command.providerMetadata?.offeredActions || []).map(action => (
              <Button key={action} size="sm" variant="outline" onClick={() => action === "SAVE_VOICE_UPDATE"
                ? void saveObservation() : void sendReply(t(`voiceAssistant.suggestion.${action}`), action)}>
                {t(`voiceAssistant.suggestion.${action}`)}
              </Button>
            ))}
          </div>
          {command.providerMetadata?.reportIntent ? <Button onClick={() => void saveObservation(true)}>
            {t("voiceAssistant.openReportDraft")}
          </Button> : null}
          {command.structuredResult?.reportDocument ? <ReportDocumentEditor document={command.structuredResult.reportDocument}
            onChange={document => setCommand(current => current ? { ...current, structuredResult: { ...current.structuredResult, reportDocument: document } } : current)} /> : null}
          <form className="flex items-end gap-2" onSubmit={event => { event.preventDefault(); void sendReply(replyText); }}>
            <label className="flex-1 text-sm">{t("voiceAssistant.replyLabel")}
              <textarea dir="auto" className="mt-1 w-full rounded-md border bg-background p-2" value={replyText}
                onChange={event => setReplyText(event.target.value)} maxLength={20000} />
            </label>
            <Button type="submit" disabled={!replyText.trim()} isLoading={replyBusy}>{t("voiceAssistant.sendReply")}</Button>
          </form>
        </fieldset>
      ) : null}

      {phase === "review" || phase === "executing" || phase === "done" ? (
        <fieldset className="space-y-3" disabled={replyBusy}>
          {/*
            What the assistant said back, in the language it was spoken to.
            This is the reply to a question ("المشروع منجز حوالي 45%…") and
            also the one thing it still needs before it can propose anything
            ("تمام، أي مهمة تقصد؟") — the same field either way, because to the
            person listening they are both simply the answer.
          */}
          {answer ? (
            <div
              className="rounded-lg border border-slate-200 p-3 dark:border-slate-700"
              dir={answer.language?.startsWith("ar") ? "rtl" : "ltr"}
            >
              <p className="text-xs uppercase opacity-60">{t("voiceAssistant.answer")}</p>
              <p className="mt-1 text-sm" aria-live="polite">{answer.text}</p>
            </div>
          ) : command?.structuredResult?.summary ? (
            <p className="text-sm font-medium">{command.structuredResult.summary}</p>
          ) : null}

          {drafts.length === 0 && !answer ? (
            <p className="text-sm opacity-70">{t("voiceAssistant.nothingUnderstood")}</p>
          ) : null}

          {clarifications.filter(item => !item.voiceActionDraftId && !item.answerText).map(question => (
            <ClarificationAnswer key={question.id} clarification={question}
              onAnswer={value => answerOther(question, value)} disabled={replyBusy || phase !== "review"} />
          ))}

          {drafts.map((draft) => {
            const needsTask = draft.missingFields.includes("target.taskId");
            const clarification = clarificationFor(draft);
            const otherQuestion = otherClarificationFor(draft);
            // Only an action aimed at a task can have its task changed. An
            // issue action is about an issue, and offering "choose another
            // task" on it is what made a standalone issue look task-bound.
            const targetsTask = !draft.targetEntityType || draft.targetEntityType.toUpperCase() === "TASK";
            const needsCorrection = needsProgressCorrection(draft);
            return (
              <div key={draft.id} className="rounded-lg border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-semibold">
                    {t(`voiceAssistant.action.${draft.actionType}`, { defaultValue: draft.actionType })}
                  </span>
                  <span className="flex items-center gap-2">
                    <Badge variant={draft.riskLevel === HIGH_RISK ? "danger" : "neutral"}>
                      {t(`voiceAssistant.risk.${draft.riskLevel}`, { defaultValue: draft.riskLevel })}
                    </Badge>
                    <span className="text-xs opacity-70">
                      {`${t("voiceAssistant.confidence")} ${Math.round(Number(draft.confidence) * 100)}%`}
                    </span>
                  </span>
                </div>

                <dl className="mt-2 grid gap-1 text-sm">
                  {payloadEntries(draft).map(([key, value]) => (
                    <div key={key} className="flex gap-2">
                      <dt className="opacity-60">
                        {t(`voiceAssistant.field.${key}`, { defaultValue: key })}
                      </dt>
                      <dd className="font-medium">{value}</dd>
                    </div>
                  ))}
                </dl>

                {draft.targetSnapshot ? (
                  <p className="mt-2 text-xs opacity-70">
                    {t("voiceAssistant.currentValues", {
                      status: draft.targetSnapshot.status,
                      progress: draft.targetSnapshot.progressPercentage,
                    })}
                  </p>
                ) : null}

                {draft.warnings.map((warning) => (
                  <p key={warning} className="mt-1 text-xs text-state-review">{warning}</p>
                ))}
                {draft.executionError ? (
                  <p className="mt-1 text-xs text-state-overdue">{draft.executionError}</p>
                ) : null}

                {needsCorrection ? (
                  <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-700 dark:bg-amber-950/30">
                    <p>{t("voiceAssistant.progressCorrectionPrompt", {
                      proposed: payloadOf(draft)?.progressPercentage,
                      current: draft.targetSnapshot?.progressPercentage,
                    })}</p>
                    <Button className="mt-2" size="sm" variant="outline" disabled={phase !== "review"}
                      onClick={() => void confirmProgressCorrection(draft)}>
                      {t("voiceAssistant.confirmCorrection")}
                    </Button>
                  </div>
                ) : null}

                {otherQuestion ? (
                  <ClarificationAnswer
                    clarification={otherQuestion}
                    onAnswer={(answer) => answerOther(otherQuestion, answer)}
                    disabled={phase !== "review"}
                  />
                ) : null}

                {needsTask || clarification ? (
                  <div className="mt-3">
                    <TaskCandidatePicker
                      projectId={projectId}
                      options={clarification?.options || []}
                      selectedTaskId={pendingSelection[draft.id] || draft.targetEntityId}
                      onSelect={(value) => void chooseTask(draft, value)}
                      disabled={phase !== "review" || Boolean(pendingSelection[draft.id])}
                    />
                  </div>
                ) : (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant={draft.selectedForExecution ? "outline" : "secondary"}
                      onClick={() => void toggleDraft(draft)}
                      disabled={phase !== "review" || Boolean(pendingSelection[draft.id])}
                    >
                      {draft.selectedForExecution
                        ? t("voiceAssistant.removeAction")
                        : t("voiceAssistant.includeAction")}
                    </Button>
                    {targetsTask ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          setPendingSelection((current) => ({ ...current, [draft.id]: "" }))
                        }
                        disabled={phase !== "review"}
                      >
                        {t("voiceAssistant.chooseAnotherTask")}
                      </Button>
                    ) : null}
                  </div>
                )}

                {pendingSelection[draft.id] === "" ? (
                  <div className="mt-3">
                    <TaskCandidatePicker
                      projectId={projectId}
                      options={[]}
                      selectedTaskId={draft.targetEntityId}
                      onSelect={(value) => void chooseTask(draft, value)}
                      disabled={phase !== "review" || Boolean(pendingSelection[draft.id])}
                    />
                  </div>
                ) : null}
              </div>
            );
          })}

          {hasHighRisk && phase === "review" ? (
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={acknowledged}
                onChange={(event) => setAcknowledged(event.target.checked)}
              />
              <span>{t("voiceAssistant.highRiskAcknowledgement")}</span>
            </label>
          ) : null}

          {phase !== "done" ? (
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => void confirm()} disabled={!canConfirm} isLoading={phase === "executing"}>
                {t("voiceAssistant.confirmAndApply")}
              </Button>
              <Button variant="ghost" onClick={() => void cancel()}>
                {t("voiceAssistant.cancel")}
              </Button>
            </div>
          ) : (
            <p className="text-sm font-medium text-state-verified">
              {t("voiceAssistant.finished")}
            </p>
          )}
        </fieldset>
      ) : null}

      {latencyLine ? <p className="text-xs opacity-50">{latencyLine}</p> : null}
    </Card>
  );
};
