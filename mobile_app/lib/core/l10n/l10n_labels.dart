import 'package:flutter/widgets.dart';

import '../../l10n/app_localizations.dart';
import '../../features/voice_command/voice_errors.dart';
import '../network/network_exceptions.dart';

extension L10nContext on BuildContext {
  AppL10n get l10n => AppL10n.of(this);
}

extension L10nLabels on AppL10n {
  String _humanise(String? value) =>
      (value ?? '').replaceAll('_', ' ').trim();

  String statusLabel(String? value) =>
      switch (value?.toLowerCase().trim()) {
        'backlog' => statusBacklog,
        'todo' => statusTodo,
        'in_progress' => statusInProgress,
        'under_review' => statusUnderReview,
        'rework_required' => statusReworkRequired,
        'done' => statusDone,
        'blocked' => statusBlocked,
        'cancelled' => statusCancelled,
        'open' => statusOpen,
        'resolved' => statusResolved,
        'closed' => statusClosed,
        'pending' => statusPending,
        'in_review' => statusInReview,
        'approved' => statusApproved,
        'rejected' => statusRejected,
        'clarification_requested' => statusClarificationRequested,
        'draft' => statusDraft,
        'submitted' => statusSubmitted,
        'proposed' => statusProposed,
        'implemented' => statusImplemented,
        'planning' => statusPlanning,
        'active' => statusActive,
        'on_hold' => statusOnHold,
        'delayed' => statusDelayed,
        'completed' => statusCompleted,
        'verified' => statusVerified,
        'on_track' => statusOnTrack,
        'at_risk' => statusAtRisk,
        _ => _humanise(value),
      };

  String priorityLabel(String? value) =>
      switch (value?.toLowerCase().trim()) {
        'low' => priorityLow,
        'medium' => priorityMedium,
        'high' => priorityHigh,
        'critical' => priorityCritical,
        'normal' => priorityNormal,
        'important' => priorityImportant,
        'info' => priorityInfo,
        _ => _humanise(value),
      };

  String disciplineLabel(String? value) =>
      switch (value?.toLowerCase().trim()) {
        'civil' => disciplineCivil,
        'architectural' || 'architecture' => disciplineArchitectural,
        'electrical' => disciplineElectrical,
        'mechanical' => disciplineMechanical,
        'structural' => disciplineStructural,
        'plumbing' => disciplinePlumbing,
        'hvac' || 'mechanical_hvac' => disciplineHvac,
        'fire_protection' => disciplineFireProtection,
        'general' => disciplineGeneral,
        'unclassified' => disciplineUnclassified,
        null || '' => disciplineUnassigned,
        _ => _humanise(value),
      };

  String describeVoiceFailure(VoiceFailure failure) => switch (failure) {
    VoiceFailure.microphonePermission => voiceMicPermissionRequired,
    VoiceFailure.recordBeforeTranscribing => voiceRecordBeforeTranscribe,
    VoiceFailure.recordBeforeAnalysis => voiceRecordBeforeAnalysis,
    VoiceFailure.nothingToRetry => voiceNoAnalysisRetry,
    VoiceFailure.nothingToConfirm => voiceNoAnalysisConfirm,
    VoiceFailure.nothingToClarify => voiceNoAnalysisClarify,
    VoiceFailure.actionUnavailable => voiceActionUnavailable,
  };

  String voiceIntentLabel(String intent) => switch (intent.toUpperCase()) {
    'UPDATE_TASK_PROGRESS' => voiceIntentUpdateProgress,
    'REPORT_ISSUE' => voiceIntentReportIssue,
    'SEND_MESSAGE' => voiceIntentSendMessage,
    'SUBMIT_SITE_REPORT' => voiceIntentSubmitReport,
    'REQUEST_CLARIFICATION' => voiceIntentRequestClarification,
    _ => _humanise(intent),
  };

  String actionCountLabel(String key) => switch (key) {
    'needsMyResponse' => collabNeedsMyResponse,
    'ownerRequests' => collabOwnerRequests,
    'requiresActionNotifications' => collabRequiresActionNotifications,
    'upcomingSiteVisits' => collabUpcomingSiteVisits,
    'aiAlertsRequiringReview' => collabAiAlertsRequiringReview,
    'tasksUnderReview' => collabTasksUnderReview,
    _ => _humanise(key),
  };

  String visitTypeLabel(String? value) => switch (value?.toUpperCase()) {
    'ROUTINE_INSPECTION' => collabVisitTypeRoutine,
    'QUALITY_AUDIT' => collabVisitTypeQuality,
    'SAFETY_INSPECTION' => collabVisitTypeSafety,
    'PROGRESS_REVIEW' => collabVisitTypeProgress,
    _ => _humanise(value),
  };

  String photoViewLabel(String value) => switch (value.toUpperCase()) {
    'FRONT' => viewFront,
    'BACK' => viewBack,
    'LEFT' => viewLeft,
    'RIGHT' => viewRight,
    'TOP' => viewTop,
    'DETAIL' => viewDetail,
    'OTHER' => viewOther,
    _ => value.toLowerCase(),
  };

  String activityLabel(String? value) {
    final key = (value ?? '')
        .trim()
        .toLowerCase()
        .replaceAll(RegExp(r'\s+'), '_');
    return switch (key) {
      'task_created' || 'created_from_ifc_suggestion' ||
      'task_created_from_ai_insight' => activityTaskCreated,
      'task_started' => activityTaskStarted,
      'task_resumed' => activityTaskResumed,
      'progress_updated' => activityProgressUpdated,
      'submitted' => activitySubmitted,
      'approved' => activityApproved,
      'review_started' => activityReviewStarted,
      'rework_requested' => activityReworkRequested,
      'rework_started' => activityReworkStarted,
      'clarification_requested' => activityClarificationRequested,
      'clarification_responded' => activityClarificationResponded,
      'comment_added' => activityCommentAdded,
      'work_update_added' => activityWorkUpdateAdded,
      'blocker_reported' => activityBlockerReported,
      'document_uploaded' => activityDocumentUploaded,
      'attachment_uploaded' => activityAttachmentUploaded,
      'site_report_verified' => activitySiteReportVerified,
      'site_visit_scheduled' => activitySiteVisitScheduled,
      'owner_request_submitted' => activityOwnerRequestSubmitted,
      'schedule_recalculated' ||
      'critical_path_calculated' => activityScheduleRecalculated,
      'reminders_dispatched' => activityRemindersDispatched,
      'project_member_assigned' => activityMemberAssigned,
      'ifc_version_uploaded' ||
      'ifc_version_activated' => activityModelVersionUploaded,
      'voice_command_executed' ||
      'ai_voice_actions_confirmed' ||
      'voice_evidence_uploaded' => activityVoiceUpdate,
      'evidence_verified' ||
      'field_submission_verified_and_update_applied' =>
        activityEvidenceVerified,
      'evidence_rejected' => activityEvidenceRejected,
      'evidence_submitted' => activityEvidenceSubmitted,
      'created' => activityCreated,
      'updated' => activityUpdated,
      _ => activityGeneric,
    };
  }

  String entityLabel(String? value) => switch (value?.toUpperCase().trim()) {
    'ISSUE' => entityIssue,
    'TASK' => entityTask,
    'SITE_REPORT' => entitySiteReport,
    'DESIGN_CHANGE' => entityDesignChange,
    'DOCUMENT' => entityDocument,
    _ => _humanise(value),
  };

  String issueCategoryLabel(String value) => switch (value) {
    'Material unavailable' => issueCategoryMaterialUnavailable,
    'Previous task incomplete' => issueCategoryPreviousTaskIncomplete,
    'Drawing unavailable' => issueCategoryDrawingUnavailable,
    'Equipment unavailable' => issueCategoryEquipmentUnavailable,
    'Labor shortage' => issueCategoryLaborShortage,
    'Site access issue' => issueCategorySiteAccess,
    'Consultant clarification required' =>
      issueCategoryConsultantClarification,
    'Technical conflict' => issueCategoryTechnicalConflict,
    'Safety restriction' => issueCategorySafetyRestriction,
    'Other' => issueCategoryOther,
    _ => value,
  };

  String describeError(Object? error) {
    if (error is VoiceException) return describeVoiceFailure(error.failure);
    if (error is! NetworkException) return errorGeneric;
    return switch (error.failure) {
      NetworkFailure.offline => errorNetwork,
      NetworkFailure.timeout => errorTimeout,
      _ => switch (error.statusCode) {
        401 => errorUnauthorized,
        403 => errorForbidden,
        404 => errorNotFound,
        409 => errorConflict,
        422 => errorValidation,
        _ => errorGeneric,
      },
    };
  }

  String describeLoginError(Object? error) {
    if (error is! NetworkException) return errorGeneric;
    return switch (error.failure) {
      NetworkFailure.offline => errorNetwork,
      NetworkFailure.timeout => errorTimeout,
      _ => switch (error.statusCode) {
        401 => loginInvalidCredentials,
        403 => loginAccountDeactivated,
        429 => loginTooManyAttempts,
        _ => errorGeneric,
      },
    };
  }
}
