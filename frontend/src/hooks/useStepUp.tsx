import { useCallback, useState } from "react";

import { StepUpDialog } from "../components/shared/StepUpDialog";
import { stepUpInfo } from "../services/axios";

export const useStepUp = () => {
  const [pending, setPending] = useState<{
    purpose: string;
    label: string;
    resolve: (value: unknown) => void;
    reject: (reason?: unknown) => void;
    action: () => Promise<unknown>;
  } | null>(null);

  const run = useCallback(<T,>(action: () => Promise<T>): Promise<T> => {
    return action().catch((error: unknown) => {
      const info = stepUpInfo(error);
      if (!info) throw error;
      return new Promise<T>((resolve, reject) => {
        setPending({
          purpose: info.purpose,
          label: info.label,
          resolve: resolve as (value: unknown) => void,
          reject,
          action: action as () => Promise<unknown>,
        });
      });
    });
  }, []);

  const dialog = pending ? (
    <StepUpDialog
      purpose={pending.purpose}
      label={pending.label}
      onVerified={async () => {
        const current = pending;
        setPending(null);
        try {
          current.resolve(await current.action());
        } catch (error) {
          current.reject(error);
        }
      }}
      onCancel={() => {
        const current = pending;
        setPending(null);
        current.reject(new Error("STEP_UP_CANCELLED"));
      }}
    />
  ) : null;

  return { run, dialog };
};
