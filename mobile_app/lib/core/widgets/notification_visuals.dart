import 'package:flutter/material.dart';

import '../theme/app_colors.dart';
import '../theme/app_radius.dart';
import '../l10n/l10n_labels.dart';
import '../../models/notification_item.dart';

abstract final class NotificationVisuals {
  static (IconData, Color) forType(String type) =>
      switch (type.toLowerCase()) {
        'task_assigned' ||
        'task_updated' ||
        'task_overdue' => (Icons.task_alt_rounded, AppColors.stateProgress),
        'review_submitted' ||
        'review_approved' => (
          Icons.fact_check_outlined,
          AppColors.stateVerified,
        ),
        'review_rejected' ||
        'rework_requested' => (Icons.replay_rounded, AppColors.stateReview),
        'issue_created' ||
        'issue_updated' => (
          Icons.report_problem_outlined,
          AppColors.destructive,
        ),
        'message' => (Icons.forum_outlined, AppColors.stateProgress),
        _ => (Icons.notifications_outlined, AppColors.primary),
      };

  static Color? forPriority(String? priority) =>
      switch (priority?.toUpperCase()) {
        'CRITICAL' => AppColors.stateOverdue,
        'IMPORTANT' => AppColors.stateReview,
        _ => null,
      };

  static bool isCritical(String? priority) =>
      priority?.toUpperCase() == 'CRITICAL';
}

class ReminderChip extends StatelessWidget {
  const ReminderChip({super.key});

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
    decoration: BoxDecoration(
      color: AppColors.muted,
      borderRadius: BorderRadius.circular(AppRadius.chip),
    ),
    child: Text(
      context.l10n.notificationReminder,
      style: const TextStyle(
        fontSize: 10,
        fontWeight: FontWeight.w700,
        color: AppColors.mutedForeground,
      ),
    ),
  );
}

extension NotificationPresentation on NotificationItem {
  (IconData, Color) get visual => NotificationVisuals.forType(type);
  Color? get accent => NotificationVisuals.forPriority(priority);
  bool get isCritical => NotificationVisuals.isCritical(priority);
}
