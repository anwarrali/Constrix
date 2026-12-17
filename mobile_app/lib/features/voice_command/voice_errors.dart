enum VoiceFailure {
  microphonePermission,
  recordBeforeTranscribing,
  recordBeforeAnalysis,
  nothingToRetry,
  nothingToConfirm,
  nothingToClarify,
  actionUnavailable,
}

class VoiceException implements Exception {
  const VoiceException(this.failure);
  final VoiceFailure failure;

  @override
  String toString() => 'VoiceException(${failure.name})';
}
