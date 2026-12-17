import 'package:flutter_test/flutter_test.dart';
import 'package:construction_field/models/voice_draft.dart';

void main() {
  Map<String, dynamic> analysisJson({
    Map<String, dynamic>? answer,
    List<Map<String, dynamic>> drafts = const [],
    String replyLanguage = 'ar',
    String status = 'NEEDS_CLARIFICATION',
  }) => {
    'id': 'analysis-1',
    'projectId': 'project-1',
    'status': status,
    'confirmationStatus': 'PENDING',
    'retryCount': 0,
    'rowVersion': 1,
    'providerMetadata': {'route': 'ACTION', 'replyLanguage': replyLanguage},
    'structuredResult': {
      'summary': 'spoken content',
      if (answer != null) 'answer': answer,
    },
    'actionDrafts': drafts,
    'clarifications': const [],
  };

  Map<String, dynamic> draftJson({List<String> missing = const []}) => {
    'id': 'draft-1',
    'sequence': 0,
    'actionType': 'UPDATE_TASK_PROGRESS',
    'extractedPayload': {'progressPercentage': 50},
    'confidence': 0.8,
    'missingFields': missing,
  };

  group('the reply follows the speaker', () {
    test('a composed sentence is preferred over the templates', () {
      final answer = VoiceAnswer.fromJson({
        'topic': 'PROJECT_PROGRESS',
        'text': 'المشروع منجز حوالي 45% لهلأ.',
        'language': 'ar',
        'textEn': 'The project is at 45% overall.',
        'textAr': 'المشروع منجز بنسبة 45% إجمالاً.',
      });
      expect(answer.textFor('en'), 'المشروع منجز حوالي 45% لهلأ.');
      expect(answer.hasText, isTrue);
    });

    test('an older backend without a composed sentence still answers', () {
      final answer = VoiceAnswer.fromJson({
        'topic': 'PROJECT_PROGRESS',
        'textEn': 'The project is at 45% overall.',
        'textAr': 'المشروع منجز بنسبة 45% إجمالاً.',
      });
      expect(answer.textFor('ar'), 'المشروع منجز بنسبة 45% إجمالاً.');
      expect(answer.textFor('en'), 'The project is at 45% overall.');
    });

    test('the analysis carries the language it was answered in', () {
      final analysis = VoiceAnalysis.fromJson(analysisJson());
      expect(analysis.replyLanguage, 'ar');
    });
  });

  group('review waits for a complete proposal', () {
    test('a draft missing its task is not reviewable', () {
      final analysis = VoiceAnalysis.fromJson(
        analysisJson(drafts: [draftJson(missing: const ['target.taskId'])]),
      );
      expect(analysis.hasProposal, isTrue);
      expect(analysis.hasCompleteProposal, isFalse);
    });

    test('a fully specified draft is reviewable', () {
      final analysis = VoiceAnalysis.fromJson(
        analysisJson(
          drafts: [draftJson()],
          status: 'READY_FOR_CONFIRMATION',
        ),
      );
      expect(analysis.hasCompleteProposal, isTrue);
    });
  });

  group('nothing a person says is met with an empty screen', () {
    test('an answered clarification no longer hides the reply', () {
      final analysis = VoiceAnalysis.fromJson(
        analysisJson(
          answer: {
            'topic': 'CLARIFICATION',
            'text': 'تمام، فهمت إن المواد الكهربائية تأخرت. بأي مهمة؟',
            'language': 'ar',
          },
          status: 'NEEDS_CLARIFICATION',
        ),
      );
      expect(analysis.isAsking, isFalse);
      expect(analysis.answered, isTrue);
      expect(analysis.hasNothingToShow, isFalse);
    });

    test('a question still on screen keeps the reply out of the way', () {
      final analysis = VoiceAnalysis.fromJson({
        ...analysisJson(
          answer: {'topic': 'CLARIFICATION', 'text': 'أي مهمة تقصد؟', 'language': 'ar'},
        ),
        'clarifications': [
          {
            'id': 'clar-1',
            'questionAr': 'أي مهمة تقصد؟',
            'questionEn': 'Which task do you mean?',
            'expectedAnswerType': 'TASK_SELECTION',
          },
        ],
      });
      expect(analysis.isAsking, isTrue);
      expect(analysis.hasNothingToShow, isFalse);
    });

    test('a command with no question, no proposal and no reply is caught', () {
      final analysis = VoiceAnalysis.fromJson(analysisJson());
      expect(analysis.isAsking, isFalse);
      expect(analysis.answered, isFalse);
      expect(analysis.hasCompleteProposal, isFalse);
      expect(analysis.hasNothingToShow, isTrue);
    });

    test('a failed command is not treated as an empty one', () {
      final analysis = VoiceAnalysis.fromJson(analysisJson(status: 'FAILED'));
      expect(analysis.failed, isTrue);
      expect(analysis.hasNothingToShow, isFalse);
    });
  });

  group('a question is asked once', () {
    test('the spoken language decides which wording is shown', () {
      final question = VoiceClarificationItem.fromJson({
        'id': 'clar-1',
        'questionAr': 'تمام، فهمت إن التقدم صار 50%. أي مهمة تقصد؟',
        'questionEn': 'Which task do you mean?',
        'expectedAnswerType': 'TASK_SELECTION',
      });
      expect(question.questionFor('ar'), startsWith('تمام'));
      expect(question.questionFor('en'), 'Which task do you mean?');
    });

    test('a missing half falls back rather than showing nothing', () {
      final question = VoiceClarificationItem.fromJson({
        'id': 'clar-2',
        'questionAr': 'شو المشكلة اللي بدك تسجلها؟',
        'questionEn': '',
        'expectedAnswerType': 'TEXT',
      });
      expect(question.questionFor('en'), 'شو المشكلة اللي بدك تسجلها؟');
    });
  });
}
