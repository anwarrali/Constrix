import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/storage/preferences_service.dart';
import 'dependency_injection.dart';

const supportedLocales = <Locale>[Locale('en'), Locale('ar')];

class LocaleState {
  const LocaleState({this.override});

  final Locale? override;

  bool get followsDevice => override == null;
}

const _localeOverride = String.fromEnvironment('APP_LOCALE');

class LocaleController extends StateNotifier<LocaleState> {
  LocaleController(this._preferences)
    : super(LocaleState(override: _read(_preferences)));

  final PreferencesService _preferences;

  static Locale? _read(PreferencesService preferences) {
    final code = _localeOverride.isNotEmpty
        ? _localeOverride
        : preferences.localeCode;
    if (code == null || code.isEmpty) return null;
    return supportedLocales.firstWhere(
      (locale) => locale.languageCode == code,
      orElse: () => const Locale('en'),
    );
  }

  Future<void> select(Locale? locale) async {
    await _preferences.setLocaleCode(locale?.languageCode);
    state = LocaleState(override: locale);
  }
}

final localeControllerProvider =
    StateNotifierProvider<LocaleController, LocaleState>(
      (ref) => LocaleController(ref.watch(preferencesProvider)),
    );
