import '../../models/task.dart';
import '../../models/user.dart';
import 'capabilities.dart';

class PermissionService {
  const PermissionService();

  bool canExecuteTask(Capabilities capabilities, User user, ProjectTask task) =>
      capabilities.has('task.update_progress') && task.canEdit(user.id);

  bool canStartTask(Capabilities capabilities, User user, ProjectTask task) =>
      canExecuteTask(capabilities, user, task) && task.canStart;

  bool canReview(Capabilities capabilities) => capabilities.has('task.review');

  bool isReadOnly(Capabilities capabilities) => !capabilities.hasAny(
        const ['task.update_progress', 'task.review', 'field_evidence.submit'],
      );

  bool canSubmitFieldEvidence(Capabilities capabilities) =>
      capabilities.has('field_evidence.submit');
}
