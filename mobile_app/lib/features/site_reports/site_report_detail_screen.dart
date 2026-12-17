import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/dependency_injection.dart';
import '../../core/constants/api_endpoints.dart';
import '../../core/l10n/l10n_labels.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_radius.dart';
import '../../core/widgets/async_views.dart';

class SiteReportDetailScreen extends ConsumerStatefulWidget {
  const SiteReportDetailScreen({super.key, required this.reportId});
  final String reportId;

  @override
  ConsumerState<SiteReportDetailScreen> createState() =>
      _SiteReportDetailScreenState();
}

class _SiteReportDetailScreenState
    extends ConsumerState<SiteReportDetailScreen> {
  late Future<Map<String, dynamic>> _report = _load();
  bool _downloading = false;

  Future<Map<String, dynamic>> _load() => ref
      .read(apiClientProvider)
      .get<Map<String, dynamic>>('/site-reports/${widget.reportId}');

  Future<void> _downloadWord(Map<String, dynamic> report) async {
    final l10n = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _downloading = true);
    try {
      final bytes = Uint8List.fromList(
        await ref
            .read(apiClientProvider)
            .getBytes(ApiEndpoints.siteReportWord(widget.reportId)),
      );
      final draft = report['reviewStatus'] == 'draft' ? '-draft' : '';
      final saved = await FilePicker.platform.saveFile(
        dialogTitle: l10n.voiceReportDownloadWord,
        fileName: 'site-report-${report['reportDate']}$draft.docx',
        type: FileType.custom,
        allowedExtensions: const ['docx'],
        bytes: bytes,
      );
      if (saved != null || kIsWeb) {
        messenger.showSnackBar(SnackBar(content: Text(l10n.voiceReportWordSaved)));
      }
    } catch (error) {
      messenger.showSnackBar(SnackBar(content: Text(l10n.describeError(error))));
    } finally {
      if (mounted) setState(() => _downloading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: AppColors.background,
    appBar: AppBar(title: Text(context.l10n.siteReportsTitle)),
    body: FutureBuilder<Map<String, dynamic>>(
      future: _report,
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          return MessageView(
            icon: Icons.error_outline_rounded,
            title: context.l10n.describeError(snapshot.error),
            message: '',
            actionLabel: context.l10n.voiceRetryAudio,
            onAction: () => setState(() { _report = _load(); }),
          );
        }
        if (!snapshot.hasData) {
          return const Center(child: CircularProgressIndicator());
        }
        final report = snapshot.data!;
        return RefreshIndicator(
          onRefresh: () async {
            setState(() { _report = _load(); });
            await _report;
          },
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
            children: [
              _Header(report: report),
              const SizedBox(height: 12),
              _ReportBody(report: report),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: _downloading ? null : () => _downloadWord(report),
                icon: _downloading
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Icon(Icons.download_rounded),
                label: Text(context.l10n.voiceReportDownloadWord),
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
              ),
            ],
          ),
        );
      },
    ),
  );
}

class _Header extends StatelessWidget {
  const _Header({required this.report});
  final Map<String, dynamic> report;

  @override
  Widget build(BuildContext context) {
    final author = (report['submittedBy'] as Map?)?['fullName'];
    final status = '${report['reviewStatus'] ?? ''}';
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.primary,
        borderRadius: BorderRadius.circular(AppRadius.panel),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.description_outlined, color: Colors.white),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  '${report['reportDate'] ?? ''}',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: Colors.white24,
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  context.l10n.statusLabel(status),
                  style: const TextStyle(color: Colors.white, fontSize: 12),
                ),
              ),
            ],
          ),
          if (author != null) ...[
            const SizedBox(height: 6),
            Text('$author', style: const TextStyle(color: Colors.white70)),
          ],
        ],
      ),
    );
  }
}

class _ReportBody extends StatelessWidget {
  const _ReportBody({required this.report});
  final Map<String, dynamic> report;

  static const _fallbackKeys = [
    'summaryText', 'workCompleted', 'workInProgress', 'delays',
    'issuesSummary', 'weatherConditions', 'workersCount', 'equipment', 'notes',
  ];

  @override
  Widget build(BuildContext context) {
    final structured = Map<String, dynamic>.from(
      (report['structuredData'] as Map?) ?? const {},
    );
    final document = structured['reportDocument'];
    final arabicUi = Localizations.localeOf(context).languageCode == 'ar';
    final children = <Widget>[];

    if (document is Map && (document['sections'] as List?)?.isNotEmpty == true) {
      final rtl = '${document['direction']}' == 'rtl' || '${document['language']}' == 'ar';
      children.add(Directionality(
        textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${document['title'] ?? ''}',
              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
            ),
            for (final raw in document['sections'] as List) ...[
              const SizedBox(height: 14),
              Text(
                '${(raw as Map)['heading'] ?? ''}',
                style: const TextStyle(
                  fontWeight: FontWeight.w700,
                  fontSize: 15,
                  color: AppColors.primary,
                ),
              ),
              const SizedBox(height: 4),
              for (final block in (raw['blocks'] as List? ?? const []))
                ..._block(Map<String, dynamic>.from(block as Map)),
            ],
          ],
        ),
      ));
    } else {
      final fields = ((report['templateSnapshot'] as Map?)?['fields'] as List? ?? const [])
          .whereType<Map>()
          .toList()
        ..sort((a, b) => ((a['order'] ?? 0) as num).compareTo((b['order'] ?? 0) as num));
      final labels = {
        for (final field in fields)
          '${field['key']}': '${arabicUi ? (field['labelAr'] ?? field['label_ar']) : (field['labelEn'] ?? field['label_en'])}',
      };
      final keys = fields.isNotEmpty
          ? fields.map((field) => '${field['key']}').toList()
          : _fallbackKeys;
      for (final key in keys) {
        final value = structured[key] ?? report[key];
        if (value == null || '$value'.trim().isEmpty || key == 'reportDate') continue;
        children
          ..add(const SizedBox(height: 12))
          ..add(Text(
            labels[key] ?? key,
            style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.primary),
          ))
          ..add(const SizedBox(height: 3))
          ..add(Text('$value', style: const TextStyle(fontSize: 14, height: 1.5)));
      }
    }

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        border: Border.all(color: AppColors.border),
        borderRadius: BorderRadius.circular(AppRadius.panel),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: children.isEmpty
            ? [Text(context.l10n.siteReportsEmpty)]
            : children,
      ),
    );
  }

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
          child: Text('${type == 'numbered_list' ? '${i + 1}.' : '•'} ${items[i]}', style: body),
        ),
      if (rows.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: DataTable(
              headingRowHeight: 36,
              dataRowMinHeight: 32,
              columns: [
                for (final header in (headers.isNotEmpty ? headers : rows.first.map((_) => '')))
                  DataColumn(label: Text(header, style: const TextStyle(fontWeight: FontWeight.w700))),
              ],
              rows: [
                for (final row in rows)
                  DataRow(cells: [
                    for (var c = 0; c < (headers.isNotEmpty ? headers.length : rows.first.length); c++)
                      DataCell(Text(c < row.length ? row[c] : '')),
                  ]),
              ],
            ),
          ),
        ),
    ];
  }
}
