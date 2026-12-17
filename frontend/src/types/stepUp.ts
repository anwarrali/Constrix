export interface StepUpChallenge {
  purpose: string;
  label: string;
  expiresAt: string;
  maxAttempts: number;
  resendAfterSeconds: number;
  delivered: boolean;
  devCode?: string;
}

export interface StepUpVerifyResult {
  purpose: string;
  verified: boolean;
  expiresAt: string;
}
