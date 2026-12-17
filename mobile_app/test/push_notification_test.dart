import 'package:flutter_test/flutter_test.dart';

import 'package:construction_field/core/push/push_controller.dart';

void main() {
  group('routeForEntity', () {
    test('a task notification opens that exact task', () {
      expect(routeForEntity('TASK', 'abc-123'), '/tasks/abc-123');
    });

    test('entity types are matched case-insensitively', () {
      expect(routeForEntity('task', 'abc-123'), '/tasks/abc-123');
    });

    test('entities with a list screen but no detail screen open the list', () {
      expect(routeForEntity('ISSUE', 'i-1'), '/issues');
      expect(routeForEntity('SITE_REPORT', 'r-1'), '/reports');
      expect(routeForEntity('DESIGN_CHANGE', 'd-1'), '/design-changes');
      expect(routeForEntity('FIELD_SUBMISSION', 'f-1'), '/evidence');
    });

    test('owner requests and site visits share the actions screen', () {
      expect(routeForEntity('OWNER_REQUEST', 'o-1'), '/actions');
      expect(routeForEntity('SITE_VISIT', 'v-1'), '/actions');
    });

    test('an entity this app has no screen for resolves to nothing', () {
      expect(routeForEntity('IFC_COMPARISON', 'c-1'), isNull);
      expect(routeForEntity('AI_INSIGHT', 'a-1'), isNull);
    });

    test('a missing or empty id never produces a route', () {
      expect(routeForEntity('TASK', null), isNull);
      expect(routeForEntity('TASK', ''), isNull);
      expect(routeForEntity(null, 'abc-123'), isNull);
    });
  });
}
