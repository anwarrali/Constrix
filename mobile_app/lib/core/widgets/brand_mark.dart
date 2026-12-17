import 'package:flutter/material.dart';

import '../l10n/l10n_labels.dart';
import '../theme/app_colors.dart';

class ConstrixMark extends StatelessWidget {
  const ConstrixMark({
    super.key,
    this.size = 32,
    this.frameColor,
    this.tailColor,
  });

  final double size;

  final Color? frameColor;

  final Color? tailColor;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: size,
    height: size,
    child: CustomPaint(
      painter: _MarkPainter(
        frame: frameColor ?? AppColors.brandInk,
        tail: tailColor ?? AppColors.brandAccent,
      ),
      isComplex: false,
      child: const SizedBox.expand(),
    ),
  );
}

class _MarkPainter extends CustomPainter {
  const _MarkPainter({required this.frame, required this.tail});

  final Color frame;
  final Color tail;

  @override
  void paint(Canvas canvas, Size size) {
    final unit = size.width / 32;
    Offset p(double x, double y) => Offset(x * unit, y * unit);

    final framePaint = Paint()
      ..color = frame
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3 * unit
      ..strokeJoin = StrokeJoin.round;

    final framePath = Path()
      ..moveTo(10.5 * unit, 2.6 * unit)
      ..lineTo(17.5 * unit, 2.6 * unit)
      ..lineTo(24.4 * unit, 9.5 * unit)
      ..lineTo(24.4 * unit, 16.5 * unit)
      ..lineTo(17.5 * unit, 23.4 * unit)
      ..lineTo(10.5 * unit, 23.4 * unit)
      ..lineTo(3.6 * unit, 16.5 * unit)
      ..lineTo(3.6 * unit, 9.5 * unit)
      ..close();
    canvas.drawPath(framePath, framePaint);

    final tailStroke = Paint()
      ..color = tail
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3 * unit
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(p(21.7, 20.7), p(23.1, 22.1), tailStroke);
    canvas.drawLine(p(27.1, 26.1), p(27.9, 26.9), tailStroke);

    final nodeRing = Paint()
      ..color = tail
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6 * unit
      ..strokeCap = StrokeCap.round;
    canvas.drawCircle(p(25.1, 24.1), 1.85 * unit, nodeRing);

    canvas.drawCircle(
      p(29, 28),
      2.6 * unit,
      Paint()
        ..color = tail
        ..style = PaintingStyle.fill,
    );
  }

  @override
  bool shouldRepaint(_MarkPainter old) =>
      old.frame != frame || old.tail != tail;
}

class ConstrixWordmark extends StatelessWidget {
  const ConstrixWordmark({super.key, this.size = 20, this.inverted = false});

  final double size;
  final bool inverted;

  @override
  Widget build(BuildContext context) {
    final ink = inverted ? Colors.white : AppColors.brandInk;
    return Text.rich(
      TextSpan(
        children: [
          TextSpan(
            text: 'Constr',
            style: TextStyle(color: ink),
          ),
          const TextSpan(
            text: 'ix',
            style: TextStyle(color: AppColors.brandAccent),
          ),
        ],
      ),
      style: TextStyle(
        fontSize: size,
        fontWeight: FontWeight.w600,
        height: 1,
        letterSpacing: -0.011 * size,
      ),
      textDirection: TextDirection.ltr,
    );
  }
}

class ConstrixLogo extends StatelessWidget {
  const ConstrixLogo({
    super.key,
    this.size = 28,
    this.inverted = false,
    this.showDescriptor = false,
  });

  final double size;
  final bool inverted;
  final bool showDescriptor;

  @override
  Widget build(BuildContext context) {
    final lockup = Row(
      mainAxisSize: MainAxisSize.min,
      textDirection: TextDirection.ltr,
      children: [
        ConstrixMark(size: size, frameColor: inverted ? Colors.white : null),
        SizedBox(width: size * 0.36),
        ConstrixWordmark(size: size * 0.72, inverted: inverted),
      ],
    );
    if (!showDescriptor) return lockup;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        lockup,
        SizedBox(height: size * 0.22),
        Text(
          context.l10n.brandDescriptor,
          style: TextStyle(
            fontSize: size * 0.34,
            fontWeight: FontWeight.w600,
            letterSpacing: 0.07 * size * 0.34,
            color: inverted ? Colors.white70 : AppColors.mutedForeground,
          ),
        ),
      ],
    );
  }
}

class BrandMark extends StatelessWidget {
  const BrandMark({super.key, this.compact = false});
  final bool compact;

  @override
  Widget build(BuildContext context) => ConstrixMark(size: compact ? 32 : 44);
}
