import 'capabilities.dart';

const _voiceActionable = <String>[
  'task.update_progress',
  'task.add_note',
  'task.comment',
  'field_evidence.submit',
  'site_report.submit',
  'issue.create',
  'message.send',
];

bool canUseVoice(Capabilities capabilities) =>
    capabilities.hasAny(_voiceActionable);
