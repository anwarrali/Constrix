import 'package:flutter/material.dart';

import '../theme/app_colors.dart';
import '../theme/app_radius.dart';
import '../l10n/l10n_labels.dart';

enum StatusTone {
  verified(AppColors.stateVerified, AppColors.stateVerifiedWash),

  progress(AppColors.stateProgress, AppColors.stateProgressWash),

  review(AppColors.stateReview, AppColors.stateReviewWash),

  overdue(AppColors.stateOverdue, AppColors.stateOverdueWash),

  blocked(AppColors.stateBlocked, AppColors.stateBlockedWash),

  idle(AppColors.stateIdle, AppColors.stateIdleWash);

  const StatusTone(this.ink, this.wash);
  final Color ink;
  final Color wash;

  static StatusTone of(String? value) => switch (value?.toLowerCase().trim()) {
    'done' ||
    'approved' ||
    'verified' ||
    'resolved' ||
    'completed' ||
    'active' ||
    'implemented' => StatusTone.verified,

    'in_progress' ||
    'submitted' ||
    'proposed' ||
    'low' ||
    'info' ||
    'normal' => StatusTone.progress,

    'under_review' ||
    'pending' ||
    'at_risk' ||
    'medium' ||
    'high' ||
    'important' ||
    'needs_clarification' => StatusTone.review,

    'overdue' ||
    'delayed' ||
    'rejected' ||
    'rework_required' ||
    'critical' => StatusTone.overdue,

    'blocked' || 'on_hold' => StatusTone.blocked,

    'cancelled' => StatusTone.idle,

    _ => StatusTone.idle,
  };
}

class StatusBadge extends StatelessWidget {
  const StatusBadge(this.value, {super.key, this.compact = false, this.label});

  final String value;

  final String? label;

  final bool compact;

  @override
  Widget build(BuildContext context) {
    final tone = StatusTone.of(value);
    return Container(
      padding: EdgeInsets.symmetric(
        horizontal: compact ? 6 : 8,
        vertical: compact ? 3 : 4,
      ),
      decoration: BoxDecoration(
        color: tone.wash,
        borderRadius: BorderRadius.circular(AppRadius.chip),
        border: Border.all(color: tone.ink.withValues(alpha: 0.22)),
      ),
      child: Text(
        label ?? context.l10n.statusLabel(value),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(
          color: tone.ink,
          fontSize: compact ? 10.5 : 11.5,
          fontWeight: FontWeight.w600,
          height: 1.2,
        ),
      ),
    );
  }
}

class PriorityBadge extends StatelessWidget {
  const PriorityBadge(this.priority, {super.key, this.importantLabel, this.criticalLabel});

  final String? priority;
  final String? importantLabel;
  final String? criticalLabel;

  @override
  Widget build(BuildContext context) {
    final value = priority?.toUpperCase();
    final (tone, text) = switch (value) {
      'CRITICAL' => (
        StatusTone.overdue,
        criticalLabel ?? context.l10n.priorityCritical,
      ),
      'IMPORTANT' => (
        StatusTone.review,
        importantLabel ?? context.l10n.priorityImportant,
      ),
      _ => (null, ''),
    };
    if (tone == null) return const SizedBox.shrink();
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      decoration: BoxDecoration(
        color: tone.wash,
        borderRadius: BorderRadius.circular(AppRadius.chip),
      ),
      child: Text(
        text,
        style: TextStyle(
          color: tone.ink,
          fontSize: 10,
          fontWeight: FontWeight.w700,
          height: 1.2,
        ),
      ),
    );
  }
}
