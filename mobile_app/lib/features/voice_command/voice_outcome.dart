import '../../l10n/app_localizations.dart';
import '../../core/l10n/l10n_labels.dart';

enum VoiceOutcome {
  success,

  partial,

  failure,

  nothing;

  static VoiceOutcome of(Iterable<VoiceActionOutcome> results) {
    final list = results.toList();
    if (list.isEmpty) return VoiceOutcome.nothing;
    final succeeded = list.where((item) => item.succeeded).length;
    if (succeeded == 0) return VoiceOutcome.failure;
    if (succeeded == list.length) return VoiceOutcome.success;
    return VoiceOutcome.partial;
  }

  bool get isAffirmative => this == VoiceOutcome.success;

  String title(AppL10n l10n) => switch (this) {
    VoiceOutcome.success => l10n.voiceOutcomeSuccessTitle,
    VoiceOutcome.partial => l10n.voiceOutcomePartialTitle,
    VoiceOutcome.failure => l10n.voiceOutcomeFailureTitle,
    VoiceOutcome.nothing => l10n.voiceOutcomeNothingTitle,
  };
}

class VoiceActionOutcome {
  const VoiceActionOutcome({
    required this.type,
    required this.succeeded,
    required this.status,
    required this.message,
    this.userMessage,
    this.errorCode,
  });

  final String type;

  final bool succeeded;

  final String status;

  final String message;

  final String? userMessage;

  final String? errorCode;

  factory VoiceActionOutcome.fromJson(Map<String, dynamic> json) =>
      VoiceActionOutcome(
        type: '${json['type'] ?? ''}',
        succeeded: json['success'] == true,
        status: '${json['status'] ?? ''}',
        message: '${json['message'] ?? ''}',
        userMessage: (json['userMessage'] as String?)?.trim().isEmpty ?? true
            ? null
            : json['userMessage'] as String?,
        errorCode: json['errorCode'] as String?,
      );

  String label(AppL10n l10n) => l10n.voiceIntentLabel(type);

  String? reason(AppL10n l10n) {
    if (succeeded) return null;
    if (userMessage != null) return userMessage;
    final text = message.toLowerCase();
    if (text.contains('unsupported fields')) {
      return l10n.voiceOutcomeRejectedFields;
    }
    return l10n.voiceOutcomeGenericFailure;
  }

  String? get outcomeText => succeeded ? userMessage : null;
}
