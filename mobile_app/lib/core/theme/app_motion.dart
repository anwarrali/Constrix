import 'package:flutter/animation.dart';

abstract final class AppMotion {
  static const Duration instant = Duration(milliseconds: 120);

  static const Duration fast = Duration(milliseconds: 220);

  static const Duration page = Duration(milliseconds: 280);

  static const Curve standard = Curves.easeOutCubic;

  static const Curve fade = Curves.easeOut;
}
