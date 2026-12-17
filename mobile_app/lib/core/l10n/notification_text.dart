import '../../l10n/app_localizations.dart';
import '../../models/notification_item.dart';

extension NotificationText on AppL10n {
  String notificationTitle(NotificationItem item) {
    final params = item.messageParams;
    return switch (item.messageKey) {
      'taskDeadline.DUE_TOMORROW' => notifTaskDueTomorrowTitle,
      'taskDeadline.DUE_TODAY' => notifTaskDueTodayTitle,
      'taskDeadline.OVERDUE' ||
      'taskDeadline.OVERDUE_SEVERAL' ||
      'taskDeadline.OVERDUE_WEEK' => notifTaskOverdueTitle,
      'siteReport.awaitingVerification' => notifSiteReportAwaitingTitle,
      'siteReport.verified' => notifSiteReportVerifiedTitle,
      'siteReport.rejected' => notifSiteReportRejectedTitle,
      'reminder.waiting' => notifReminderWaitingTitle(_label(params)),
      'reminder.escalation' =>
        notifReminderEscalationTitle(_label(params)),
      'stepUp.codeRequested' => notifStepUpRequestedTitle,
      _ => item.title,
    };
  }

  String notificationBody(NotificationItem item) {
    final params = item.messageParams;
    return switch (item.messageKey) {
      'taskDeadline.DUE_TOMORROW' =>
        notifTaskDueTomorrowBody(_p(params, 'name')),
      'taskDeadline.DUE_TODAY' => notifTaskDueTodayBody(_p(params, 'name')),
      'taskDeadline.OVERDUE' => notifTaskOverdueBody(_p(params, 'name')),
      'taskDeadline.OVERDUE_SEVERAL' =>
        notifTaskOverdueSeveralBody(_p(params, 'name')),
      'taskDeadline.OVERDUE_WEEK' =>
        notifTaskOverdueWeekBody(_p(params, 'name')),
      'siteReport.awaitingVerification' =>
        notifSiteReportAwaitingBody(_p(params, 'project')),
      'siteReport.verified' => notifSiteReportVerifiedBody(
        _p(params, 'date'),
        _p(params, 'reviewer'),
      ),
      'siteReport.rejected' => notifSiteReportRejectedBody(
        _p(params, 'date'),
        _p(params, 'reviewer'),
        _p(params, 'reason'),
      ),
      'reminder.waiting' => notifReminderWaitingBody(
        _target(_p(params, 'target')),
        _p(params, 'sequence'),
      ),
      'reminder.escalation' =>
        notifReminderEscalationBody(_target(_p(params, 'target'))),
      'stepUp.codeRequested' =>
        notifStepUpRequestedBody(_action(params)),
      _ => item.message,
    };
  }

  String _target(String raw) {
    return switch (raw.toLowerCase().replaceAll(' ', '_')) {
      'owner_request' => reminderTargetOwnerRequest,
      'message' => reminderTargetMessage,
      'site_report' => reminderTargetSiteReport,
      'consultation' => reminderTargetConsultation,
      'issue' => reminderTargetIssue,
      'task' => reminderTargetTask,
      'design_change' => reminderTargetDesignChange,
      'document' => reminderTargetDocument,
      _ => raw,
    };
  }

  String _label(Map<String, dynamic> params) {
    final label = _p(params, 'label');
    final siteReport = RegExp(r'^Site report (.+)$').firstMatch(label);
    if (siteReport != null) return reminderLabelSiteReport(siteReport.group(1)!);
    final shared = RegExp(r'^(.+) shared with you$').firstMatch(label);
    if (shared != null) return reminderLabelShared(_target(shared.group(1)!));
    return label;
  }

  String _action(Map<String, dynamic> params) {
    final action = _p(params, 'action');
    final code = _p(params, 'purpose').isNotEmpty
        ? _p(params, 'purpose')
        : switch (action) {
      'Change your password' => 'security.change_password',
      'Change a user\'s role' => 'admin.change_user_role',
      'Deactivate a user' => 'admin.deactivate_user',
      'Permanently delete a user' => 'admin.delete_user',
      'Reset another user\'s password' => 'admin.reset_user_password',
      'Change roles and permissions' => 'admin.change_permissions',
            _ => '',
          };
    return switch (code) {
      'security.change_password' => stepUpPurposeSecurityChangePassword,
      'admin.change_user_role' => stepUpPurposeAdminChangeUserRole,
      'admin.deactivate_user' => stepUpPurposeAdminDeactivateUser,
      'admin.delete_user' => stepUpPurposeAdminDeleteUser,
      'admin.reset_user_password' => stepUpPurposeAdminResetUserPassword,
      'admin.change_permissions' => stepUpPurposeAdminChangePermissions,
      _ => action,
    };
  }

  static String _p(Map<String, dynamic> params, String name) =>
      params[name]?.toString() ?? '';
}
