import 'dart:async';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/dependency_injection.dart';
import '../../core/auth/voice_access.dart';
import '../../core/theme/app_colors.dart';
import '../../core/widgets/async_views.dart';
import '../../core/l10n/l10n_labels.dart';
import '../../core/theme/app_radius.dart';
import '../../core/theme/app_spacing.dart';
import '../../models/voice_draft.dart';
import '../../models/task.dart';
import '../../services/voice_service.dart';
import '../projects/project_context_view_model.dart';
import 'voice_outcome.dart';
import 'voice_view_model.dart';
import '../../core/auth/capabilities.dart';

class VoiceScreen extends ConsumerStatefulWidget {
  const VoiceScreen({super.key, this.taskId});
  final String? taskId;

  @override
  ConsumerState<VoiceScreen> createState() => _VoiceScreenState();
}

class _VoiceScreenState extends ConsumerState<VoiceScreen> {
  VoiceViewModel? _viewModel;
  final _manual = TextEditingController();
  final _composer = TextEditingController();
  final _scroll = ScrollController();
  final List<_ChatEntry> _thread = [];
  bool _lastInputWasVoice = true;
  Timer? _uiTimer;
  VoiceAnalysis? _analysis;
  String? _error;
  bool _analyzing = false;
  List<ProjectTask> _tasks = const [];
  String? _selectedTaskId;
  bool _loadingTasks = false;
  String? _savedReportId;
  bool _savingReport = false;
  bool _downloadingWord = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final project = ref.read(projectContextProvider).selected;
    if (_viewModel == null && project != null) {
      _selectedTaskId = widget.taskId;
      _viewModel = VoiceViewModel(
        project.id,
        VoiceProcessingService(ref.read(apiClientProvider)),
      );
      _loadTasks(project.id);
    }
  }

  @override
  void dispose() {
    _uiTimer?.cancel();
    _viewModel?.dispose();
    _manual.dispose();
    _composer.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (!canUseVoice(capabilitiesOf(ref))) {
      return Scaffold(
        appBar: AppBar(title: Text(context.l10n.voiceTitle)),
        body: MessageView(
          icon: Icons.mic_off_rounded,
          title: context.l10n.voiceUnavailableTitle,
          message: context.l10n.voiceUnavailableBody,
        ),
      );
    }
    final project = ref.watch(projectContextProvider).selected;
    if (project == null || _viewModel == null) {
      return Scaffold(
        appBar: AppBar(title: Text(context.l10n.voiceTitle)),
        body: MessageView(
          icon: Icons.apartment_rounded,
          title: context.l10n.commonNoProjectSelected,
          message: context.l10n.commonSelectProjectFirst,
        ),
      );
    }
    final viewModel = _viewModel!;
    final lastAssistant = _thread.lastIndexWhere(
      (entry) => entry.kind == _EntryKind.assistant,
    );
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        backgroundColor: AppColors.primary,
        foregroundColor: Colors.white,
        titleSpacing: 0,
        title: Row(
          children: [
            const CircleAvatar(
              radius: 18,
              backgroundColor: Colors.white24,
              child: Icon(Icons.auto_awesome_rounded, color: Colors.white, size: 19),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    context.l10n.voiceTitle,
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                  ),
                  Text(
                    _analyzing ? context.l10n.chatTyping : project.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 12, color: Colors.white70),
                  ),
                ],
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: context.l10n.chatNewConversation,
            onPressed: _analyzing || _savingReport ? null : _cancelTranscript,
            icon: const Icon(Icons.add_comment_outlined),
          ),
        ],
      ),
      body: Column(
        children: [
          if (widget.taskId == null)
            Padding(
              padding: const EdgeInsets.fromLTRB(AppSpacing.page, 10, AppSpacing.page, 4),
              child: DropdownButtonFormField<String?>(
                value: _selectedTaskId,
                isExpanded: true,
                isDense: true,
                decoration: InputDecoration(
                  labelText: context.l10n.voiceTaskContext,
                  prefixIcon: const Icon(Icons.task_alt_outlined, size: 20),
                ),
                items: [
                  DropdownMenuItem<String?>(
                    value: null,
                    child: Text(context.l10n.voiceLetAiSuggest, overflow: TextOverflow.ellipsis),
                  ),
                  ..._tasks.map(
                    (task) => DropdownMenuItem<String?>(
                      value: task.id,
                      child: Text('${task.code} · ${task.name}', overflow: TextOverflow.ellipsis),
                    ),
                  ),
                ],
                onChanged: _loadingTasks ? null : (value) => setState(() => _selectedTaskId = value),
              ),
            ),
          Expanded(
            child: ListView(
              controller: _scroll,
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: const EdgeInsets.fromLTRB(AppSpacing.page, 12, AppSpacing.page, 16),
              children: [
                _AssistantBubble(text: context.l10n.chatWelcome),
                if (_thread.isEmpty) ...[
                  const SizedBox(height: 8),
                  const _SafetyNotice(),
                ],
                for (var i = 0; i < _thread.length; i++) ...[
                  const SizedBox(height: 10),
                  _entry(context, _thread[i], interactive: i == lastAssistant && !_analyzing),
                ],
                if (_analyzing) ...[
                  const SizedBox(height: 10),
                  _TypingBubble(label: context.l10n.chatTyping),
                ],
              ],
            ),
          ),
          if (_error != null)
            Container(
              width: double.infinity,
              color: AppColors.stateOverdueWash,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
              child: Row(
                children: [
                  const Icon(Icons.error_outline_rounded, color: AppColors.destructive, size: 18),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(_error!, style: const TextStyle(color: AppColors.destructive, fontSize: 13)),
                  ),
                  IconButton(
                    visualDensity: VisualDensity.compact,
                    onPressed: () => setState(() => _error = null),
                    icon: const Icon(Icons.close_rounded, size: 18),
                  ),
                ],
              ),
            ),
          _Composer(
            controller: _composer,
            recording: viewModel.status == VoiceDraftStatus.recording,
            recordingDuration: viewModel.duration,
            busy: _analyzing,
            hint: context.l10n.chatTypeHint,
            recordingLabel: context.l10n.chatRecording,
            onChanged: () => setState(() {}),
            onSendText: _sendText,
            onMicTap: _startRecording,
            onHoldStart: kIsWeb ? null : _holdStart,
            onHoldEnd: kIsWeb ? null : _holdEnd,
            onStopAndSend: _stopAndSend,
            onCancelRecording: () async {
              await _run(viewModel.abandon);
              _uiTimer?.cancel();
            },
          ),
        ],
      ),
    );
  }

  Widget _entry(BuildContext context, _ChatEntry entry, {required bool interactive}) {
    switch (entry.kind) {
      case _EntryKind.userVoice:
        return _VoiceNoteBubble(
          duration: entry.duration,
          transcript: entry.text,
          seed: entry.seed,
        );
      case _EntryKind.userText:
        return _UserTextBubble(text: entry.text);
      case _EntryKind.assistant:
        final analysis = interactive ? (_analysis ?? entry.analysis!) : entry.analysis!;
        final spoken = analysis.replyLanguage.isNotEmpty
            ? analysis.replyLanguage
            : Localizations.localeOf(context).languageCode;
        if (!interactive) {
          final title = analysis.hasReportDraft
              ? '📄 ${analysis.reportDocument!['title'] ?? context.l10n.voiceReportDraftTitle}'
              : analysis.failed
              ? (analysis.errorDetail ?? context.l10n.voiceNoResponse)
              : analysis.answer?.textFor(spoken) ?? context.l10n.voiceNoResponse;
          return _AssistantBubble(text: title);
        }
        if (analysis.hasReportDraft && !analysis.isAsking) {
          return _ReportDraftCard(
            document: analysis.reportDocument!,
            savedReportId: _savedReportId,
            saving: _savingReport,
            downloading: _downloadingWord,
            onSave: _saveReport,
            onDownloadWord: _downloadWord,
            onDone: _cancelTranscript,
          );
        }
        if (analysis.isAsking) {
          return _ClarificationCard(
            clarification: analysis.clarifications.first,
            language: analysis.replyLanguage,
            busy: _analyzing,
            onAnswer: _answerClarification,
            onCancel: _cancelTranscript,
          );
        }
        if (analysis.hasCompleteProposal) {
          return _AnalysisReviewCard(
            analysis: analysis,
            onCancel: _cancelTranscript,
            onConfirm: _confirm,
          );
        }
        if (analysis.failed) {
          return _AssistantBubble(
            text: analysis.errorDetail ?? context.l10n.voiceNoResponse,
            error: true,
            action: _lastInputWasVoice
                ? TextButton.icon(
                    onPressed: _retryAnalysis,
                    icon: const Icon(Icons.refresh_rounded, size: 18),
                    label: Text(context.l10n.voiceRetryAudio),
                  )
                : null,
          );
        }
        if (analysis.answered) {
          return _AssistantBubble(text: analysis.answer!.textFor(spoken));
        }
        return _AssistantBubble(text: context.l10n.voiceNoResponse);
    }
  }

  void _scrollToEnd() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scroll.hasClients) return;
      _scroll.animateTo(
        _scroll.position.maxScrollExtent + 200,
        duration: const Duration(milliseconds: 250),
        curve: Curves.easeOut,
      );
    });
  }

  Future<void> _startRecording() async {
    final viewModel = _viewModel!;
    if (_analyzing || viewModel.status == VoiceDraftStatus.recording) return;
    await _run(viewModel.start);
    if (viewModel.status == VoiceDraftStatus.recording) _startUiUpdates();
  }

  Future<void> _stopAndSend() async {
    final viewModel = _viewModel!;
    if (viewModel.status != VoiceDraftStatus.recording) return;
    await _run(viewModel.stop);
    _uiTimer?.cancel();
    if (viewModel.status == VoiceDraftStatus.recorded) await _analyzeRecording();
  }

  Future<void> _sendText() async {
    final text = _composer.text.trim();
    if (text.length < 2 || _analyzing) return;
    final l10n = context.l10n;
    _viewModel!.outputLanguage =
        _reportLanguage(context);
    _composer.clear();
    setState(() {
      _thread.add(_ChatEntry.userText(text));
      _analyzing = true;
      _error = null;
      _lastInputWasVoice = false;
    });
    _scrollToEnd();
    try {
      final result = await _viewModel!.sendText(text, taskId: _selectedTaskId);
      _analysis = result;
      _thread.add(_ChatEntry.assistant(result));
    } catch (error) {
      _error = l10n.describeError(error);
      if (_composer.text.isEmpty) _composer.text = text;
    } finally {
      _analyzing = false;
      if (mounted) setState(() {});
      _scrollToEnd();
    }
  }

  static const _minimumHold = Duration(milliseconds: 400);

  DateTime? _holdStartedAt;

  Future<void> _holdStart() async {
    final viewModel = _viewModel!;
    if (viewModel.status == VoiceDraftStatus.uploading ||
        viewModel.status == VoiceDraftStatus.transcribing ||
        viewModel.status == VoiceDraftStatus.recording) {
      return;
    }
    _holdStartedAt = DateTime.now();
    await _run(viewModel.start);
    if (viewModel.status == VoiceDraftStatus.recording) _startUiUpdates();
  }

  Future<void> _holdEnd() async {
    final viewModel = _viewModel!;
    final startedAt = _holdStartedAt;
    _holdStartedAt = null;
    if (viewModel.status != VoiceDraftStatus.recording) return;

    if (startedAt != null &&
        DateTime.now().difference(startedAt) < _minimumHold) {
      await _run(viewModel.abandon);
      _uiTimer?.cancel();
      if (mounted) {
        setState(() => _error = context.l10n.voiceHoldToRecordHint);
      }
      return;
    }

    await _run(viewModel.stop);
    _uiTimer?.cancel();
    if (viewModel.status == VoiceDraftStatus.recorded) {
      await _analyzeRecording();
    }
  }

  Future<void> _analyzeRecording() async {
    final viewModel = _viewModel!;
    viewModel.outputLanguage =
        _reportLanguage(context);
    final voiceEntry = _ChatEntry.userVoice(viewModel.duration);
    setState(() {
      _thread.add(voiceEntry);
      _analyzing = true;
      _lastInputWasVoice = true;
      _error = null;
    });
    _scrollToEnd();
    final l10n = context.l10n;
    try {
      final result = await viewModel.analyze(
        taskId: _selectedTaskId,
        onChanged: () {
          if (mounted) setState(() {});
        },
      );
      _manual.text = result.rawTranscript ?? '';
      _analysis = result;
      voiceEntry.text = result.failed ? '' : (result.lastUserMessage ?? '');
      _thread.add(_ChatEntry.assistant(result));
    } catch (error) {
      _error = l10n.describeError(error);
    } finally {
      _analyzing = false;
    }
    if (mounted) setState(() {});
    _scrollToEnd();
  }

  Future<void> _loadTasks(String projectId) async {
    setState(() => _loadingTasks = true);
    try {
      _tasks = await ref
          .read(taskRepositoryProvider)
          .list(projectId, assignedOnly: true);
    } catch (_) {
      _tasks = const [];
    } finally {
      _loadingTasks = false;
      if (mounted) setState(() {});
    }
  }

  void _startUiUpdates() {
    _uiTimer?.cancel();
    _uiTimer = Timer.periodic(const Duration(milliseconds: 100), (_) {
      if (!mounted) return;
      setState(() {});
      final viewModel = _viewModel;
      if (viewModel != null &&
          viewModel.status != VoiceDraftStatus.recording &&
          !viewModel.isPlaying) {
        _uiTimer?.cancel();
      }
    });
  }

  Future<void> _retryAnalysis() async {
    final l10n = context.l10n;
    setState(() {
      _analyzing = true;
      _error = null;
    });
    try {
      final result = await _viewModel!.retryAnalysis(() {
        if (mounted) setState(() {});
      });
      _analysis = result;
      _manual.text = result.rawTranscript ?? '';
      if (_thread.isNotEmpty && _thread.last.kind == _EntryKind.assistant) {
        _thread.last.analysis = result;
      } else {
        _thread.add(_ChatEntry.assistant(result));
      }
    } catch (error) {
      _error = l10n.describeError(error);
    } finally {
      _analyzing = false;
      if (mounted) setState(() {});
    }
  }

  Future<void> _run(Future<void> Function() action) async {
    final l10n = context.l10n;
    try {
      await action();
      _error = null;
    } catch (error) {
      _error = l10n.describeError(error);
    }
    if (mounted) setState(() {});
  }

  Future<void> _saveReport() async {
    final l10n = context.l10n;
    setState(() {
      _savingReport = true;
      _error = null;
    });
    try {
      _savedReportId = await _viewModel!.saveReport();
    } catch (error) {
      _error = l10n.describeError(error);
    } finally {
      _savingReport = false;
      if (mounted) setState(() {});
    }
  }

  Future<void> _downloadWord() async {
    final reportId = _savedReportId;
    if (reportId == null) return;
    final l10n = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    setState(() {
      _downloadingWord = true;
      _error = null;
    });
    try {
      final Uint8List bytes = await _viewModel!.reportWord(reportId);
      final day = DateTime.now().toIso8601String().substring(0, 10);
      final saved = await FilePicker.platform.saveFile(
        dialogTitle: l10n.voiceReportDownloadWord,
        fileName: 'site-report-$day.docx',
        type: FileType.custom,
        allowedExtensions: const ['docx'],
        bytes: bytes,
      );
      if (saved != null || kIsWeb) {
        messenger.showSnackBar(SnackBar(content: Text(l10n.voiceReportWordSaved)));
      }
    } catch (error) {
      _error = l10n.describeError(error);
    } finally {
      _downloadingWord = false;
      if (mounted) setState(() {});
    }
  }

  Future<void> _cancelTranscript() async {
    await _viewModel!.delete();
    _manual.clear();
    _analysis = null;
    _savedReportId = null;
    _thread.clear();
    _composer.clear();
    _error = null;
    if (mounted) setState(() {});
  }

  Future<void> _confirm(List<VoiceDraftConfirmation> actions) async {
    final l10n = context.l10n;
    setState(() => _analyzing = true);
    try {
      final raw = await _viewModel!.confirm(actions);
      if (!mounted) return;
      final results = raw.map(VoiceActionOutcome.fromJson).toList();
      await showDialog<void>(
        context: context,
        builder: (context) => _OutcomeDialog(results: results),
      );
    } catch (error) {
      _error = l10n.describeError(error);
    } finally {
      _analyzing = false;
      if (mounted) setState(() {});
    }
  }

  Future<void> _answerClarification(
    String clarificationId,
    String answer,
  ) async {
    final l10n = context.l10n;
    setState(() => _analyzing = true);
    try {
      final updated = await _viewModel!.answerClarification(
        clarificationId,
        answer,
      );
      if (!mounted) return;
      setState(() => _analysis = updated);
    } catch (error) {
      _error = l10n.describeError(error);
    } finally {
      _analyzing = false;
      if (mounted) setState(() {});
    }
  }
}

class _ReportDraftCard extends StatelessWidget {
  const _ReportDraftCard({
    required this.document,
    required this.savedReportId,
    required this.saving,
    required this.downloading,
    required this.onSave,
    required this.onDownloadWord,
    required this.onDone,
  });

  final Map<String, dynamic> document;
  final String? savedReportId;
  final bool saving;
  final bool downloading;
  final VoidCallback onSave;
  final VoidCallback onDownloadWord;
  final VoidCallback onDone;

  List<Widget> _block(Map<String, dynamic> block) {
    const body = TextStyle(fontSize: 14, height: 1.5);
    final type = '${block['type'] ?? 'paragraph'}';
    final text = '${block['text'] ?? ''}'.trim();
    final items = (block['items'] as List? ?? const []).map((e) => '$e').toList();
    final headers = (block['headers'] as List? ?? const []).map((e) => '$e').toList();
    final rows = (block['rows'] as List? ?? const [])
        .map((row) => (row as List).map((e) => '$e').toList())
        .toList();
    return [
      if (text.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 6),
          child: Text(
            text,
            style: type == 'note'
                ? body.copyWith(fontStyle: FontStyle.italic, color: AppColors.mutedForeground)
                : body,
          ),
        ),
      for (var i = 0; i < items.length; i++)
        Padding(
          padding: const EdgeInsetsDirectional.only(start: 6, bottom: 3),
          child: Text(
            '${type == 'numbered_list' ? '${i + 1}.' : '•'} ${items[i]}',
            style: body,
          ),
        ),
      if (rows.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 6),
          child: Text(
            [
              if (headers.isNotEmpty) headers.join(' | '),
              ...rows.map((row) => row.join(' | ')),
            ].join('\n'),
            style: body,
          ),
        ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final rtl = '${document['direction']}' == 'rtl' || '${document['language']}' == 'ar';
    final sections = (document['sections'] as List? ?? const [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    final saved = savedReportId != null;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(AppRadius.panel),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.description_outlined, size: 20, color: AppColors.primary),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  context.l10n.voiceReportDraftTitle,
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Directionality(
            textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${document['title'] ?? ''}',
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
                ),
                if ('${document['subtitle'] ?? ''}'.trim().isNotEmpty &&
                    document['subtitle'] != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(
                      '${document['subtitle']}',
                      style: const TextStyle(color: AppColors.mutedForeground),
                    ),
                  ),
                for (final section in sections) ...[
                  const SizedBox(height: 12),
                  Text(
                    '${section['heading'] ?? ''}',
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
                  ),
                  const SizedBox(height: 4),
                  for (final block in (section['blocks'] as List? ?? const []))
                    ..._block(Map<String, dynamic>.from(block as Map)),
                ],
              ],
            ),
          ),
          const SizedBox(height: 10),
          Text(
            saved ? context.l10n.voiceReportSavedHint : context.l10n.voiceReportAddMoreHint,
            style: const TextStyle(fontSize: 12, color: AppColors.mutedForeground),
          ),
          const SizedBox(height: 12),
          if (!saved)
            FilledButton.icon(
              onPressed: saving ? null : onSave,
              icon: saving
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                    )
                  : const Icon(Icons.save_alt_rounded),
              label: Text(context.l10n.voiceReportSave),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
            )
          else
            FilledButton.icon(
              onPressed: downloading ? null : onDownloadWord,
              icon: downloading
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                    )
                  : const Icon(Icons.download_rounded),
              label: Text(context.l10n.voiceReportDownloadWord),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
            ),
          const SizedBox(height: 6),
          TextButton(
            onPressed: saving || downloading ? null : onDone,
            child: Text(saved ? context.l10n.voiceReportNewUpdate : context.l10n.voiceReportDiscard),
          ),
        ],
      ),
    );
  }
}

class _ClarificationCard extends StatefulWidget {
  const _ClarificationCard({
    required this.clarification,
    required this.onAnswer,
    required this.onCancel,
    this.language = '',
    this.busy = false,
  });

  final VoiceClarificationItem clarification;

  final String language;

  final bool busy;
  final Future<void> Function(String, String) onAnswer;
  final VoidCallback onCancel;

  @override
  State<_ClarificationCard> createState() => _ClarificationCardState();
}

class _ClarificationCardState extends State<_ClarificationCard> {
  final _controller = TextEditingController();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(AppSpacing.lg),
    decoration: BoxDecoration(
      color: AppColors.stateReviewWash,
      borderRadius: BorderRadius.circular(AppRadius.panel),
      border: Border.all(color: AppColors.stateReview.withValues(alpha: .35)),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          context.l10n.voiceClarificationTitle,
          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 8),
        Builder(
          builder: (context) {
            final spoken = widget.language.isNotEmpty
                ? widget.language
                : Localizations.localeOf(context).languageCode;
            return Text(
              widget.clarification.questionFor(spoken),
              textDirection: spoken.startsWith('ar')
                  ? TextDirection.rtl
                  : TextDirection.ltr,
              style: const TextStyle(fontSize: 16, height: 1.5),
            );
          },
        ),
        if (widget.clarification.options.isNotEmpty) ...[
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            children: widget.clarification.options
                .map(
                  (option) => ActionChip(
                    label: Text('${option['label'] ?? option['value']}'),
                    onPressed: () =>
                        setState(() => _controller.text = '${option['value']}'),
                  ),
                )
                .toList(),
          ),
        ],
        const SizedBox(height: 12),
        TextField(
          controller: _controller,
          keyboardType: widget.clarification.expectedAnswerType == 'NUMBER'
              ? TextInputType.number
              : TextInputType.text,
          decoration: InputDecoration(
            labelText: context.l10n.voiceClarificationAnswerLabel,
            hintText: context.l10n.voiceClarificationAnswerHint,
          ),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: OutlinedButton(
                onPressed: widget.busy ? null : widget.onCancel,
                child: Text(context.l10n.commonCancel),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: FilledButton(
                onPressed: widget.busy
                    ? null
                    : () {
                        final answer = _controller.text.trim();
                        if (answer.isNotEmpty) {
                          widget.onAnswer(widget.clarification.id, answer);
                        }
                      },
                child: widget.busy
                    ? const SizedBox(
                        height: 18,
                        width: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : Text(context.l10n.voiceContinue),
              ),
            ),
          ],
        ),
      ],
    ),
  );
}

class _AnalysisReviewCard extends StatefulWidget {
  const _AnalysisReviewCard({
    required this.analysis,
    required this.onCancel,
    required this.onConfirm,
  });
  final VoiceAnalysis analysis;
  final VoidCallback onCancel;
  final Future<void> Function(List<VoiceDraftConfirmation>) onConfirm;

  @override
  State<_AnalysisReviewCard> createState() => _AnalysisReviewCardState();
}

class _AnalysisReviewCardState extends State<_AnalysisReviewCard> {
  final Map<String, bool> _selected = {};
  final Map<String, TextEditingController> _editors = {};
  bool _highRiskAcknowledged = false;

  List<VoiceActionDraftItem> get _drafts => widget.analysis.actionDrafts;

  @override
  void initState() {
    super.initState();
    _sync();
  }

  @override
  void didUpdateWidget(covariant _AnalysisReviewCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.analysis, widget.analysis)) _sync();
  }

  void _sync() {
    final live = {for (final draft in _drafts) draft.id};
    for (final id in _editors.keys.toList()) {
      if (!live.contains(id)) _editors.remove(id)!.dispose();
    }
    _selected.removeWhere((id, _) => !live.contains(id));
    for (final draft in _drafts) {
      _selected.putIfAbsent(draft.id, () => true);
      _editors.putIfAbsent(
        draft.id,
        () => TextEditingController(text: _initialValue(draft)),
      );
    }
  }

  String _initialValue(VoiceActionDraftItem draft) {
    final payload = draft.userEditedPayload ?? draft.extractedPayload;
    final value = draft.actionType == 'UPDATE_TASK_PROGRESS'
        ? payload['progressPercentage']
        : payload['content'] ??
              payload['description'] ??
              payload['summaryText'];
    return value?.toString() ?? '';
  }

  String? _reasonFor(VoiceActionDraftItem draft) {
    final suggestions = widget.analysis.result?.suggestedActions ?? const [];
    if (draft.sequence < 0 || draft.sequence >= suggestions.length) return null;
    final suggestion = suggestions[draft.sequence];
    return suggestion.type == draft.actionType ? suggestion.reason : null;
  }

  @override
  void dispose() {
    for (final editor in _editors.values) {
      editor.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final analysis = widget.analysis;
    final result = analysis.result!;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(AppRadius.panel),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.auto_awesome_rounded, color: AppColors.accent),
              const SizedBox(width: 9),
              Expanded(
                child: Text(
                  context.l10n.voiceReviewUnderstood,
                  style: const TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            context.l10n.voiceChooseActions,
            style: const TextStyle(
              color: AppColors.stateReview,
              fontWeight: FontWeight.w700,
            ),
          ),
          _section(context.l10n.voiceTranscript, analysis.rawTranscript ?? ''),
          _section(context.l10n.voiceAiSummary, result.summary),
          _section(
            context.l10n.voiceTask,
            '${result.detectedTask['taskTitle'] ?? context.l10n.voiceSelectTask}',
          ),
          if (result.progress['mentioned'] == true)
            _section(
              context.l10n.voiceProgressLabel,
              context.l10n.voiceProgressMentioned(
                '${result.progress['percentage']}',
              ),
            ),
          if (result.workCompleted.isNotEmpty)
            _section(
              context.l10n.voiceWorkCompleted,
              result.workCompleted.join('\n• '),
            ),
          if (result.problems.isNotEmpty)
            _section(
              context.l10n.voiceProblems,
              result.problems
                  .map(
                    (problem) =>
                        '${problem['type']}: ${problem['description']}',
                  )
                  .join('\n'),
            ),
          const SizedBox(height: AppSpacing.lg),
          Text(
            context.l10n.voiceSuggestedActions,
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w800,
              color: AppColors.mutedForeground,
              letterSpacing: .7,
            ),
          ),
          const SizedBox(height: 8),
          if (_drafts.isEmpty)
            Text(context.l10n.voiceNoSafeAction)
          else
            ..._drafts.map((draft) {
              final selected = _selected[draft.id] ?? false;
              final reason = _reasonFor(draft);
              return Card(
                key: ValueKey(draft.id),
                margin: const EdgeInsets.only(bottom: 10),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      CheckboxListTile(
                        contentPadding: EdgeInsets.zero,
                        value: selected,
                        onChanged: (value) => setState(
                          () => _selected[draft.id] = value ?? false,
                        ),
                        title: Text(
                          context.l10n.voiceIntentLabel(draft.actionType),
                          style: const TextStyle(fontWeight: FontWeight.w800),
                        ),
                        subtitle: Text(
                          [
                            if (reason != null && reason.isNotEmpty) reason,
                            context.l10n.voiceConfidence(
                              (draft.confidence * 100).round(),
                            ),
                          ].join('\n'),
                        ),
                        controlAffinity: ListTileControlAffinity.leading,
                      ),
                      if (_editableDraft(draft))
                        TextField(
                          controller: _editors[draft.id],
                          enabled: selected,
                          keyboardType:
                              draft.actionType == 'UPDATE_TASK_PROGRESS'
                              ? TextInputType.number
                              : TextInputType.multiline,
                          maxLines: draft.actionType == 'UPDATE_TASK_PROGRESS'
                              ? 1
                              : 3,
                          decoration: InputDecoration(
                            labelText:
                                draft.actionType == 'UPDATE_TASK_PROGRESS'
                                ? context.l10n.voiceConfirmedProgress
                                : context.l10n.voiceReviewEditValue,
                          ),
                        ),
                    ],
                  ),
                ),
              );
            }),
          if (_hasSelectedHighRisk)
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _highRiskAcknowledged,
              onChanged: (value) =>
                  setState(() => _highRiskAcknowledged = value ?? false),
              title: Text(context.l10n.voiceReviewedAffected),
            ),
          const SizedBox(height: AppSpacing.md),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: widget.onCancel,
                  child: Text(context.l10n.voiceDiscard),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: FilledButton(
                  onPressed:
                      _selectedDrafts.isNotEmpty &&
                          (!_hasSelectedHighRisk || _highRiskAcknowledged)
                      ? () => widget.onConfirm(_confirmedActions())
                      : null,
                  child: Text(context.l10n.voiceConfirmSelected),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _section(String title, String value) => Padding(
    padding: const EdgeInsets.only(top: AppSpacing.lg),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w800,
            color: AppColors.mutedForeground,
            letterSpacing: .7,
          ),
        ),
        const SizedBox(height: 5),
        Text(value, style: const TextStyle(height: 1.45)),
      ],
    ),
  );

  List<VoiceActionDraftItem> get _selectedDrafts =>
      [for (final draft in _drafts) if (_selected[draft.id] ?? false) draft];

  bool get _hasSelectedHighRisk =>
      _selectedDrafts.any((draft) => draft.riskLevel == 'HIGH');

  bool _editableDraft(VoiceActionDraftItem draft) {
    final payload = draft.userEditedPayload ?? draft.extractedPayload;
    return draft.actionType == 'UPDATE_TASK_PROGRESS' ||
        payload.containsKey('content') ||
        payload.containsKey('description') ||
        payload.containsKey('summaryText');
  }

  List<VoiceDraftConfirmation> _confirmedActions() => [
    for (final draft in _selectedDrafts)
      VoiceDraftConfirmation(
        draftId: draft.id,
        targetId: draft.targetEntityId,
        payload: _editedPayload(draft, _editors[draft.id]?.text ?? ''),
      ),
  ];

  Map<String, dynamic> _editedPayload(
    VoiceActionDraftItem draft,
    String value,
  ) {
    final payload = Map<String, dynamic>.from(
      draft.userEditedPayload ?? draft.extractedPayload,
    );
    if (draft.actionType == 'UPDATE_TASK_PROGRESS') {
      payload['progressPercentage'] = double.tryParse(value);
    } else if (payload.containsKey('content')) {
      payload['content'] = value.trim();
    } else if (payload.containsKey('description')) {
      payload['description'] = value.trim();
    } else if (payload.containsKey('summaryText')) {
      payload['summaryText'] = value.trim();
    }
    return payload;
  }
}

class _SafetyNotice extends StatelessWidget {
  const _SafetyNotice();
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(15),
    decoration: BoxDecoration(
      color: AppColors.stateVerifiedWash,
      borderRadius: BorderRadius.circular(AppRadius.panel),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Icon(Icons.shield_outlined, color: AppColors.stateVerified),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            context.l10n.voicePrivacyNote,
            style: const TextStyle(fontSize: 12, height: 1.45),
          ),
        ),
      ],
    ),
  );
}

class _OutcomeDialog extends StatelessWidget {
  const _OutcomeDialog({required this.results});

  final List<VoiceActionOutcome> results;

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final outcome = VoiceOutcome.of(results);
    final (icon, tone) = switch (outcome) {
      VoiceOutcome.success => (
        Icons.verified_user_outlined,
        AppColors.stateVerified,
      ),
      VoiceOutcome.partial => (
        Icons.warning_amber_rounded,
        AppColors.stateReview,
      ),
      VoiceOutcome.failure => (
        Icons.error_outline_rounded,
        AppColors.destructive,
      ),
      VoiceOutcome.nothing => (
        Icons.info_outline_rounded,
        AppColors.stateProgress,
      ),
    };
    final succeeded = results.where((item) => item.succeeded).length;

    return AlertDialog(
      icon: Icon(icon, color: tone),
      title: Text(outcome.title(l10n), textAlign: TextAlign.center),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (outcome == VoiceOutcome.nothing)
              Text(l10n.voiceOutcomeNothingBody)
            else ...[
              Text(
                l10n.voiceActionsSucceeded(succeeded, results.length),
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: AppSpacing.sm),
              for (final result in results)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: _OutcomeRow(result: result),
                ),
            ],
          ],
        ),
      ),
      actions: [
        FilledButton(
          onPressed: () => Navigator.pop(context),
          child: Text(context.l10n.commonDone),
        ),
      ],
    );
  }
}

class _OutcomeRow extends StatelessWidget {
  const _OutcomeRow({required this.result});

  final VoiceActionOutcome result;

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final tone = result.succeeded
        ? AppColors.stateVerified
        : AppColors.destructive;
    final reason = result.reason(l10n);
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(
          result.succeeded
              ? Icons.check_circle_outline_rounded
              : Icons.cancel_outlined,
          size: 18,
          color: tone,
        ),
        const SizedBox(width: 8),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                result.label(l10n),
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              Text(
                result.succeeded
                    ? l10n.voiceOutcomeExecuted
                    : l10n.voiceOutcomeNotExecuted,
                style: TextStyle(color: tone, fontSize: 12),
              ),
              if (result.outcomeText != null) ...[
                const SizedBox(height: 2),
                Text(
                  result.outcomeText!,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
              if (reason != null) ...[
                const SizedBox(height: 2),
                Text(
                  '${l10n.voiceOutcomeReason}: $reason',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

enum _EntryKind { userVoice, userText, assistant }

class _ChatEntry {
  _ChatEntry.userVoice(this.duration)
      : kind = _EntryKind.userVoice,
        text = '',
        seed = DateTime.now().millisecond;
  _ChatEntry.userText(this.text)
      : kind = _EntryKind.userText,
        duration = Duration.zero,
        seed = 0;
  _ChatEntry.assistant(VoiceAnalysis this.analysis)
      : kind = _EntryKind.assistant,
        text = '',
        duration = Duration.zero,
        seed = 0;

  final _EntryKind kind;
  final Duration duration;
  final int seed;

  String text;
  VoiceAnalysis? analysis;
}

const _bubbleRadius = 16.0;

class _AssistantBubble extends StatelessWidget {
  const _AssistantBubble({required this.text, this.error = false, this.action});
  final String text;
  final bool error;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Align(
    alignment: AlignmentDirectional.centerStart,
    child: ConstrainedBox(
      constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * .82),
      child: Container(
        padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
        decoration: BoxDecoration(
          color: error ? AppColors.stateOverdueWash : Colors.white,
          border: Border.all(color: AppColors.border),
          borderRadius: const BorderRadiusDirectional.only(
            topStart: Radius.circular(4),
            topEnd: Radius.circular(_bubbleRadius),
            bottomStart: Radius.circular(_bubbleRadius),
            bottomEnd: Radius.circular(_bubbleRadius),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              text,
              textDirection: _directionOf(text),
              style: TextStyle(
                fontSize: 15,
                height: 1.45,
                color: error ? AppColors.destructive : AppColors.foreground,
              ),
            ),
            if (action != null) action!,
          ],
        ),
      ),
    ),
  );
}

class _UserTextBubble extends StatelessWidget {
  const _UserTextBubble({required this.text});
  final String text;

  @override
  Widget build(BuildContext context) => Align(
    alignment: AlignmentDirectional.centerEnd,
    child: ConstrainedBox(
      constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * .82),
      child: Container(
        padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
        decoration: const BoxDecoration(
          color: AppColors.primary,
          borderRadius: BorderRadiusDirectional.only(
            topStart: Radius.circular(_bubbleRadius),
            topEnd: Radius.circular(4),
            bottomStart: Radius.circular(_bubbleRadius),
            bottomEnd: Radius.circular(_bubbleRadius),
          ),
        ),
        child: Text(
          text,
          textDirection: _directionOf(text),
          style: const TextStyle(color: Colors.white, fontSize: 15, height: 1.45),
        ),
      ),
    ),
  );
}

class _VoiceNoteBubble extends StatelessWidget {
  const _VoiceNoteBubble({
    required this.duration,
    required this.transcript,
    required this.seed,
  });
  final Duration duration;
  final String transcript;
  final int seed;

  @override
  Widget build(BuildContext context) {
    final seconds = duration.inSeconds < 1 ? 1 : duration.inSeconds;
    final label = '${seconds ~/ 60}:${(seconds % 60).toString().padLeft(2, '0')}';
    return Align(
      alignment: AlignmentDirectional.centerEnd,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * .78),
        child: Container(
          padding: const EdgeInsets.fromLTRB(10, 8, 14, 8),
          decoration: const BoxDecoration(
            color: AppColors.primary,
            borderRadius: BorderRadiusDirectional.only(
              topStart: Radius.circular(_bubbleRadius),
              topEnd: Radius.circular(4),
              bottomStart: Radius.circular(_bubbleRadius),
              bottomEnd: Radius.circular(_bubbleRadius),
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const CircleAvatar(
                    radius: 16,
                    backgroundColor: Colors.white24,
                    child: Icon(Icons.mic_rounded, color: Colors.white, size: 18),
                  ),
                  const SizedBox(width: 8),
                  for (var i = 0; i < 26; i++)
                    Container(
                      width: 3,
                      height: 6.0 + ((i * 7 + seed) % 13) * 1.6,
                      margin: const EdgeInsets.symmetric(horizontal: 1),
                      decoration: BoxDecoration(
                        color: Colors.white70,
                        borderRadius: BorderRadius.circular(2),
                      ),
                    ),
                  const SizedBox(width: 8),
                  Text(label, style: const TextStyle(color: Colors.white, fontSize: 12)),
                ],
              ),
              if (transcript.trim().isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  transcript,
                  textDirection: _directionOf(transcript),
                  style: const TextStyle(color: Colors.white70, fontSize: 13, height: 1.4),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _TypingBubble extends StatefulWidget {
  const _TypingBubble({required this.label});
  final String label;

  @override
  State<_TypingBubble> createState() => _TypingBubbleState();
}

class _TypingBubbleState extends State<_TypingBubble>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1200),
  )..repeat();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Align(
    alignment: AlignmentDirectional.centerStart,
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: Colors.white,
        border: Border.all(color: AppColors.border),
        borderRadius: BorderRadius.circular(_bubbleRadius),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          AnimatedBuilder(
            animation: _controller,
            builder: (_, __) => Row(
              children: [
                for (var i = 0; i < 3; i++)
                  Container(
                    width: 7,
                    height: 7,
                    margin: const EdgeInsets.symmetric(horizontal: 2),
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: AppColors.mutedForeground.withValues(
                        alpha: .3 + .7 * (((_controller.value * 3 - i) % 3) < 1 ? 1 : 0),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Text(
            widget.label,
            style: const TextStyle(fontSize: 13, color: AppColors.mutedForeground),
          ),
        ],
      ),
    ),
  );
}

class _Composer extends StatelessWidget {
  const _Composer({
    required this.controller,
    required this.recording,
    required this.recordingDuration,
    required this.busy,
    required this.hint,
    required this.recordingLabel,
    required this.onChanged,
    required this.onSendText,
    required this.onMicTap,
    required this.onStopAndSend,
    required this.onCancelRecording,
    this.onHoldStart,
    this.onHoldEnd,
  });

  final TextEditingController controller;
  final bool recording;
  final Duration recordingDuration;
  final bool busy;
  final String hint;
  final String recordingLabel;
  final VoidCallback onChanged;
  final VoidCallback onSendText;
  final VoidCallback onMicTap;
  final VoidCallback onStopAndSend;
  final VoidCallback onCancelRecording;
  final VoidCallback? onHoldStart;
  final VoidCallback? onHoldEnd;

  @override
  Widget build(BuildContext context) {
    final hasText = controller.text.trim().isNotEmpty;
    final seconds = recordingDuration.inSeconds;
    return Container(
      decoration: const BoxDecoration(
        color: Colors.white,
        border: Border(top: BorderSide(color: AppColors.border)),
      ),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(10, 8, 10, 8),
          child: recording
              ? Row(
                  children: [
                    IconButton(
                      onPressed: onCancelRecording,
                      icon: const Icon(Icons.delete_outline_rounded, color: AppColors.destructive),
                    ),
                    const Icon(Icons.fiber_manual_record, color: AppColors.destructive, size: 14),
                    const SizedBox(width: 6),
                    Text(
                      '${seconds ~/ 60}:${(seconds % 60).toString().padLeft(2, '0')}',
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        recordingLabel,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: AppColors.mutedForeground, fontSize: 13),
                      ),
                    ),
                    _RoundButton(icon: Icons.send_rounded, onTap: onStopAndSend),
                  ],
                )
              : Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Expanded(
                      child: TextField(
                        controller: controller,
                        enabled: !busy,
                        minLines: 1,
                        maxLines: 5,
                        textInputAction: TextInputAction.newline,
                        onChanged: (_) => onChanged(),
                        decoration: InputDecoration(
                          hintText: hint,
                          filled: true,
                          fillColor: AppColors.well,
                          isDense: true,
                          contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(24),
                            borderSide: BorderSide.none,
                          ),
                          enabledBorder: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(24),
                            borderSide: BorderSide.none,
                          ),
                          focusedBorder: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(24),
                            borderSide: const BorderSide(color: AppColors.ring),
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    if (hasText)
                      _RoundButton(icon: Icons.send_rounded, onTap: busy ? null : onSendText)
                    else
                      GestureDetector(
                        onLongPressStart: busy || onHoldStart == null ? null : (_) => onHoldStart!(),
                        onLongPressEnd: busy || onHoldEnd == null ? null : (_) => onHoldEnd!(),
                        child: _RoundButton(icon: Icons.mic_rounded, onTap: busy ? null : onMicTap),
                      ),
                  ],
                ),
        ),
      ),
    );
  }
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({required this.icon, required this.onTap});
  final IconData icon;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Material(
    color: onTap == null ? AppColors.borderStrong : AppColors.primary,
    shape: const CircleBorder(),
    child: InkWell(
      customBorder: const CircleBorder(),
      onTap: onTap,
      child: SizedBox(
        width: 48,
        height: 48,
        child: Icon(icon, color: Colors.white, size: 22),
      ),
    ),
  );
}

TextDirection _directionOf(String text) =>
    RegExp(r'[؀-ۿ]').hasMatch(text) ? TextDirection.rtl : TextDirection.ltr;

String _reportLanguage(BuildContext context) =>
    Localizations.localeOf(context).languageCode.startsWith('ar') ? 'ar' : 'en';
