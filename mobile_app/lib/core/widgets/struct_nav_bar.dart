import 'package:flutter/material.dart';

import '../theme/app_colors.dart';
import '../theme/app_motion.dart';
import '../theme/app_radius.dart';

class ShellDestination {
  const ShellDestination({
    required this.path,
    required this.icon,
    required this.label,
    this.selectedIcon,
  });

  final String path;
  final IconData icon;
  final IconData? selectedIcon;

  final String Function(BuildContext) label;
}

class NavCenterAction {
  const NavCenterAction({
    required this.icon,
    required this.label,
    required this.onPressed,
  });

  final IconData icon;
  final String label;
  final VoidCallback onPressed;
}

class StructNavBar extends StatelessWidget {
  const StructNavBar({
    super.key,
    required this.destinations,
    required this.selectedIndex,
    required this.onSelected,
    this.centerAction,
  });

  final List<ShellDestination> destinations;

  final int selectedIndex;

  final ValueChanged<int> onSelected;
  final NavCenterAction? centerAction;

  int get _centerSlot => destinations.length ~/ 2;

  int get _slotCount => destinations.length + (centerAction == null ? 0 : 1);

  int _slotOf(int index) =>
      centerAction == null || index < _centerSlot ? index : index + 1;

  static const double _barHeight = 62;
  static const double _indicatorWidth = 46;
  static const double _indicatorHeight = 30;

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.viewInsetsOf(context).bottom > 0) {
      return const SizedBox.shrink();
    }

    final children = <Widget>[];
    for (var index = 0; index < destinations.length; index++) {
      if (centerAction != null && index == _centerSlot) {
        children.add(Expanded(child: _CenterAction(action: centerAction!)));
      }
      children.add(
        Expanded(
          child: _DestinationSlot(
            destination: destinations[index],
            selected: index == selectedIndex,
            onTap: () => onSelected(index),
          ),
        ),
      );
    }
    if (centerAction != null && _centerSlot == destinations.length) {
      children.add(Expanded(child: _CenterAction(action: centerAction!)));
    }

    return Container(
      decoration: const BoxDecoration(
        color: AppColors.navSurface,
        border: Border(top: BorderSide(color: AppColors.navBorder)),
      ),
      child: SafeArea(
        top: false,
        child: SizedBox(
          height: _barHeight,
          child: LayoutBuilder(
            builder: (context, constraints) {
              final slotWidth = constraints.maxWidth / _slotCount;
              final slot = _slotOf(selectedIndex < 0 ? 0 : selectedIndex);
              return Stack(
                children: [
                  AnimatedPositionedDirectional(
                    duration: AppMotion.fast,
                    curve: AppMotion.standard,
                    start:
                        slot * slotWidth + (slotWidth - _indicatorWidth) / 2,
                    top: 6,
                    width: _indicatorWidth,
                    height: _indicatorHeight,
                    child: AnimatedOpacity(
                      duration: AppMotion.fast,
                      curve: AppMotion.fade,
                      opacity: selectedIndex < 0 ? 0 : 1,
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          color: AppColors.navMark.withValues(alpha: .18),
                          borderRadius:
                              BorderRadius.circular(AppRadius.control),
                        ),
                      ),
                    ),
                  ),
                  Row(children: children),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

class _DestinationSlot extends StatelessWidget {
  const _DestinationSlot({
    required this.destination,
    required this.selected,
    required this.onTap,
  });

  final ShellDestination destination;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final label = destination.label(context);
    final tint = selected ? AppColors.navMark : AppColors.navForeground;
    return Semantics(
      button: true,
      selected: selected,
      label: label,
      child: InkWell(
        onTap: onTap,
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              selected ? (destination.selectedIcon ?? destination.icon)
                  : destination.icon,
              size: 22,
              color: tint,
            ),
            const SizedBox(height: 4),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 2),
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                semanticsLabel: '',
                style: TextStyle(
                  fontSize: 10.5,
                  height: 1.1,
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                  color: selected ? Colors.white : AppColors.navForeground,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _CenterAction extends StatelessWidget {
  const _CenterAction({required this.action});
  final NavCenterAction action;

  @override
  Widget build(BuildContext context) => Semantics(
    button: true,
    label: action.label,
    child: Tooltip(
      message: action.label,
      child: Center(
        child: InkResponse(
          onTap: action.onPressed,
          radius: 30,
          child: Container(
            width: 48,
            height: 48,
            decoration: BoxDecoration(
              color: AppColors.accent,
              shape: BoxShape.circle,
              boxShadow: [
                BoxShadow(
                  color: AppColors.accent.withValues(alpha: .35),
                  blurRadius: 14,
                  offset: const Offset(0, 4),
                ),
              ],
            ),
            child: Icon(action.icon, color: Colors.white, size: 24),
          ),
        ),
      ),
    ),
  );
}
