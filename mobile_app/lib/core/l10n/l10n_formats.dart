import 'package:flutter/widgets.dart';
import 'package:intl/intl.dart';

extension L10nFormats on BuildContext {
  String get _localeName => Localizations.localeOf(this).toLanguageTag();

  static String _westernDigits(String value) {
    const arabicIndicZero = 0x0660;
    return value.replaceAllMapped(RegExp('[٠-٩]'), (match) {
      final digit = match.group(0)!.codeUnitAt(0) - arabicIndicZero;
      return '$digit';
    });
  }

  String formatShortDate(DateTime value) =>
      _westernDigits(DateFormat.MMMd(_localeName).format(value.toLocal()));

  String formatDateTime(DateTime value) => _westernDigits(
    DateFormat.MMMd(_localeName).add_jm().format(value.toLocal()),
  );

  String formatTime(DateTime value) =>
      _westernDigits(DateFormat.jm(_localeName).format(value.toLocal()));

  String formatInt(num value) => _westernDigits(
    NumberFormat.decimalPattern(_localeName).format(value),
  );

  String formatPercent(num value) {
    final format = NumberFormat.percentPattern(_localeName)
      ..maximumFractionDigits = 0;
    return _westernDigits(format.format(value / 100));
  }

  String formatClock(Duration value) {
    final minutes = value.inMinutes.toString().padLeft(2, '0');
    final seconds = (value.inSeconds % 60).toString().padLeft(2, '0');
    return '$minutes:$seconds';
  }
}
