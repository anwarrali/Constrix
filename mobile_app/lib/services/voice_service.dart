import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show kIsWeb;

import '../core/constants/api_endpoints.dart';
import '../core/network/api_client.dart';
import '../core/network/network_exceptions.dart';
import '../models/voice_draft.dart';
import '../features/voice_command/voice_errors.dart';

class RecordedAudioFormat {
  const RecordedAudioFormat(this.extension, this.mimeType);

  final String extension;
  final String mimeType;

  static RecordedAudioFormat detect(Uint8List bytes) {
    bool matches(List<int> magic, [int offset = 0]) {
      if (bytes.length < offset + magic.length) return false;
      for (var index = 0; index < magic.length; index++) {
        if (bytes[offset + index] != magic[index]) return false;
      }
      return true;
    }

    if (matches(const [0x1A, 0x45, 0xDF, 0xA3])) {
      return const RecordedAudioFormat('webm', 'audio/webm');
    }
    if (matches(const [0x66, 0x74, 0x79, 0x70], 4)) {
      return const RecordedAudioFormat('m4a', 'audio/mp4');
    }
    if (matches(const [0x52, 0x49, 0x46, 0x46]) &&
        matches(const [0x57, 0x41, 0x56, 0x45], 8)) {
      return const RecordedAudioFormat('wav', 'audio/wav');
    }
    if (matches(const [0x49, 0x44, 0x33]) ||
        (bytes.length >= 2 && bytes[0] == 0xFF && (bytes[1] & 0xE0) == 0xE0)) {
      return const RecordedAudioFormat('mp3', 'audio/mpeg');
    }
    return const RecordedAudioFormat('webm', 'audio/webm');
  }
}

Future<MultipartFile> _recordedAudioPart(String source) async {
  if (!kIsWeb) {
    return MultipartFile.fromFile(
      source,
      filename: source.split(RegExp(r'[/\\]')).last,
      contentType: DioMediaType.parse('audio/mp4'),
    );
  }
  final response = await Dio().get<List<int>>(
    source,
    options: Options(responseType: ResponseType.bytes),
  );
  final bytes = Uint8List.fromList(response.data ?? const <int>[]);
  final format = RecordedAudioFormat.detect(bytes);
  return MultipartFile.fromBytes(
    bytes,
    filename: 'voice.${format.extension}',
    contentType: DioMediaType.parse(format.mimeType),
  );
}

class VoiceProcessingService {
  VoiceProcessingService(this._api);
  final ApiClient _api;

  Future<VoiceAnalysis> createAnalysis({
    required String projectId,
    required String filePath,
    required Duration duration,
    required String requestId,
    String? taskId,
    String? conversationId,
    String outputLanguage = 'en',
    ProgressCallback? onSendProgress,
  }) async {
    final form = FormData.fromMap({
      'project_id': projectId,
      'new_conversation': conversationId == null,
      'report_preview': 'true',
      'output_language': outputLanguage == 'ar' ? 'ar' : 'en',
      if (conversationId != null) 'conversation_id': conversationId,
      if (taskId != null) 'task_id': taskId,
      'duration_seconds': duration.inSeconds,
      'idempotency_key': requestId,
      'audio': await _recordedAudioPart(filePath),
    });
    final data = await _api.upload<Map<String, dynamic>>(
      ApiEndpoints.voiceCommands,
      form,
      onSendProgress: onSendProgress,
      receiveTimeout: const Duration(seconds: 120),
    );
    return VoiceAnalysis.fromJson(data);
  }

  Future<VoiceAnalysis> sendText({
    required String projectId,
    required String text,
    required String requestId,
    String? taskId,
    String? conversationId,
    String outputLanguage = 'en',
  }) async {
    final data = await _api.post<Map<String, dynamic>>(
      ApiEndpoints.voiceTextMessage,
      data: {
        'projectId': projectId,
        'text': text,
        'idempotencyKey': requestId,
        'outputLanguage': outputLanguage == 'ar' ? 'ar' : 'en',
        if (taskId != null) 'taskId': taskId,
        if (conversationId != null) 'conversationId': conversationId,
      },
    );
    return VoiceAnalysis.fromJson(data);
  }

  Future<String> saveAsSiteReport({
    required VoiceAnalysis analysis,
    required String outputLanguage,
  }) async {
    var current = analysis;
    if (!current.isSavedUpdate) {
      final saved = await _api.patch<Map<String, dynamic>>(
        ApiEndpoints.voiceSaveUpdate(current.id),
        data: {
          'transcript':
              current.normalizedTranscript ?? current.rawTranscript ?? '',
          'category': 'GENERAL_OBSERVATION',
          'rowVersion': current.rowVersion,
        },
      );
      final next = VoiceAnalysis.fromJson(saved);
      if (next.failed) {
        throw NetworkException(next.errorDetail);
      }
      current = VoiceAnalysis(
        id: next.id,
        projectId: next.projectId,
        status: next.status,
        confirmationStatus: next.confirmationStatus,
        retryCount: next.retryCount,
        rowVersion: next.rowVersion,
        isSavedUpdate: true,
        reportDocument: analysis.reportDocument,
      );
    }
    final report = await _api.post<Map<String, dynamic>>(
      ApiEndpoints.voiceSiteReportDraft(current.id),
      data: {
        'idempotencyKey': 'report-${current.id}',
        'outputLanguage': outputLanguage == 'ar' ? 'ar' : 'en',
        if (analysis.reportDocument != null)
          'reportDocument': analysis.reportDocument,
      },
    );
    return '${report['id']}';
  }

  Future<Uint8List> siteReportWord(String reportId) async =>
      Uint8List.fromList(await _api.getBytes(ApiEndpoints.siteReportWord(reportId)));

  Future<Map<String, dynamic>> actionHistory(String projectId) =>
      _api.get<Map<String, dynamic>>(
        ApiEndpoints.aiActions,
        query: {'project_id': projectId, 'page_size': 50},
      );

  Future<Map<String, dynamic>> revertAction({
    required String actionId,
    required String requestId,
    required String reason,
  }) => _api.post<Map<String, dynamic>>(
    ApiEndpoints.revertAiAction(actionId),
    data: {'requestId': requestId, 'reason': reason},
  );

  Future<VoiceAnalysis> retryAnalysis(String analysisId) async {
    final data = await _api.post<Map<String, dynamic>>(
      ApiEndpoints.retryVoiceAnalysis(analysisId),
    );
    return VoiceAnalysis.fromJson(data);
  }

  Future<List<Map<String, dynamic>>> confirmActions(
    String analysisId,
    List<VoiceDraftConfirmation> actions,
    VoiceAnalysis analysis,
  ) async {
    if (actions.isEmpty) {
      throw const VoiceException(VoiceFailure.nothingToConfirm);
    }
    final known = {for (final draft in analysis.actionDrafts) draft.id: draft};
    final selectedIds = [for (final action in actions) action.draftId];
    if (selectedIds.any((id) => !known.containsKey(id))) {
      throw const VoiceException(VoiceFailure.actionUnavailable);
    }

    var current = analysis;
    for (final action in actions) {
      final draft = known[action.draftId]!;
      final data = await _api.put<Map<String, dynamic>>(
        ApiEndpoints.voiceDraft(analysisId, draft.id),
        data: {
          'targetId': action.targetId ?? draft.targetEntityId,
          'payload': action.payload ?? draft.extractedPayload,
          'selectedForExecution': true,
          'rowVersion': current.rowVersion,
        },
      );
      current = VoiceAnalysis.fromJson(data);
    }
    final confirmedData = await _api.post<Map<String, dynamic>>(
      ApiEndpoints.confirmVoiceCommand(analysisId),
      data: {
        'selectedDraftIds': selectedIds,
        'rowVersion': current.rowVersion,
        'detailedConfirmation': selectedIds.any(
          (id) => known[id]!.riskLevel == 'HIGH',
        ),
      },
    );
    current = VoiceAnalysis.fromJson(confirmedData);
    final executedData = await _api.post<Map<String, dynamic>>(
      ApiEndpoints.executeVoiceCommand(analysisId),
      data: {'rowVersion': current.rowVersion},
    );
    current = VoiceAnalysis.fromJson(executedData);
    return current.actionResults;
  }

  Future<VoiceAnalysis> answerClarification({
    required VoiceAnalysis analysis,
    required String clarificationId,
    required String answer,
  }) async {
    final data = await _api.post<Map<String, dynamic>>(
      ApiEndpoints.voiceClarifications(analysis.id),
      data: {'clarificationId': clarificationId, 'answerText': answer},
    );
    return VoiceAnalysis.fromJson(data);
  }

  Future<VoiceTranscription> transcribe({
    required String projectId,
    required String filePath,
    ProgressCallback? onSendProgress,
  }) async {
    final form = FormData.fromMap({
      'project_id': projectId,
      'audio': await _recordedAudioPart(filePath),
    });
    final data = await _api.upload<Map<String, dynamic>>(
      ApiEndpoints.aiTranscribe,
      form,
      onSendProgress: onSendProgress,
    );
    return VoiceTranscription(
      transcript: data['transcript'] as String? ?? '',
      language: data['language'] as String? ?? 'auto',
      model: data['model'] as String? ?? '',
    );
  }

  Future<VoiceIntentProposal> analyze({
    required String projectId,
    required String transcript,
  }) async {
    final data = await _api.post<Map<String, dynamic>>(
      ApiEndpoints.aiAnalyzeCommand,
      data: {'projectId': projectId, 'transcript': transcript},
    );
    final action = data['proposedAction'] as Map<String, dynamic>? ?? const {};
    final validation = data['validation'] as Map<String, dynamic>? ?? const {};
    return VoiceIntentProposal(
      intentType: _intent('${action['actionType'] ?? 'unknown'}'),
      projectId: '${action['projectId'] ?? projectId}',
      taskId: action['taskId']?.toString(),
      confidence: (action['confidence'] as num?)?.toDouble(),
      requiresConfirmation: action['requiresConfirmation'] as bool? ?? true,
      detectedEntities: {
        if (action['taskReference'] != null)
          'taskReference': action['taskReference'],
        if (action['issueTitle'] != null) 'issueTitle': action['issueTitle'],
        if (action['requiresClarification'] == true)
          'requiresClarification': true,
      },
      proposedChanges: {
        if (action['progressPercentage'] != null)
          'progressPercentage': action['progressPercentage'],
        if (action['status'] != null) 'status': action['status'],
        if (action['description'] != null) 'description': action['description'],
      },
      warnings: (validation['warnings'] as List? ?? const [])
          .map((value) => '$value')
          .toList(),
      validationErrors: (validation['errors'] as List? ?? const [])
          .map((value) => '$value')
          .toList(),
    );
  }

  VoiceIntentType _intent(String value) => VoiceIntentType.values.firstWhere(
    (intent) => intent.value == value,
    orElse: () => VoiceIntentType.unknown,
  );
}
