import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../core/push/push_controller.dart';
import '../core/theme/app_theme.dart';
import '../l10n/app_localizations.dart';
import 'app_router.dart';
import 'locale_controller.dart';

class ConstructionFieldApp extends ConsumerWidget {
  const ConstructionFieldApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.watch(pushLifecycleProvider);
    return _buildApp(context, ref);
  }

  Widget _buildApp(BuildContext context, WidgetRef ref) => MaterialApp.router(
    title: 'Constrix',
    debugShowCheckedModeBanner: false,
    theme: AppTheme.light,
    localizationsDelegates: const [
      AppL10n.delegate,
      GlobalMaterialLocalizations.delegate,
      GlobalWidgetsLocalizations.delegate,
      GlobalCupertinoLocalizations.delegate,
    ],
    supportedLocales: supportedLocales,
    locale: ref.watch(localeControllerProvider).override,
    routerConfig: ref.watch(routerProvider),
  );
}
