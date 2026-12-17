import 'dart:async';
import 'dart:io' show Platform;
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/dependency_injection.dart';
import '../../app/app_router.dart';
import '../../repositories/notification_repository.dart';
import '../../services/push_notification_service.dart';
import '../auth/session_manager.dart';
import '../storage/preferences_service.dart';

String? routeForEntity(String? entityType, String? entityId) {
  if (entityType == null || entityId == null || entityId.isEmpty) return null;
  return switch (entityType.toUpperCase()) {
    'TASK' => '/tasks/$entityId',
    'ISSUE' => '/issues',
    'SITE_REPORT' => '/reports',
    'DESIGN_CHANGE' => '/design-changes',
    'FIELD_SUBMISSION' => '/evidence',
    'OWNER_REQUEST' || 'SITE_VISIT' => '/actions',
    _ => null,
  };
}

class PushController {
  PushController(this._ref, this._service, this._repository, this._preferences);

  final Ref _ref;
  final PushNotificationService _service;
  final NotificationRepository _repository;
  final PreferencesService _preferences;

  final _subscriptions = <StreamSubscription<Object?>>[];
  bool _started = false;
  String? _registeredToken;

  final _foregroundNotifier = ValueNotifier<int>(0);
  ValueListenable<int> get foregroundMessages => _foregroundNotifier;

  Future<void> start() async {
    if (_started) return;
    _started = true;

    final available = await _service.initialize();
    if (!available) {
      _started = false;
      return;
    }

    final token = await _service.currentToken();
    if (token != null) await _registerToken(token);

    _subscriptions.add(
      _service.onTokenRefresh.listen((refreshed) {
        unawaited(_registerToken(refreshed));
      }),
    );
    _subscriptions.add(
      _service.onMessage.listen((_) => _foregroundNotifier.value++),
    );
    _subscriptions.add(_service.onNotificationTap.listen(_openNotification));
  }

  Future<void> stop() async {
    for (final subscription in _subscriptions) {
      await subscription.cancel();
    }
    _subscriptions.clear();

    final deviceId = _preferences.pushDeviceId;
    if (_registeredToken != null || deviceId != null) {
      try {
        await _repository.unregisterDevice(
          token: _registeredToken,
          deviceId: deviceId,
        );
      } catch (error) {
        debugPrint('Could not unregister the push device: $error');
      }
    }
    await _service.deleteToken();
    _registeredToken = null;
    _started = false;
  }

  Future<void> _registerToken(String token) async {
    if (token == _registeredToken) return;
    try {
      await _repository.registerDevice(
        token: token,
        platform: Platform.isIOS ? 'ios' : 'android',
        deviceId: await _deviceId(),
        deviceName: _deviceName(),
      );
      _registeredToken = token;
    } catch (error) {
      debugPrint('Could not register this device for push: $error');
    }
  }

  Future<String> _deviceId() async {
    final existing = _preferences.pushDeviceId;
    if (existing != null && existing.isNotEmpty) return existing;
    final random = Random.secure();
    final id = List.generate(
      16,
      (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0'),
    ).join();
    await _preferences.setPushDeviceId(id);
    return id;
  }

  String _deviceName() => Platform.isIOS ? 'iOS device' : 'Android device';

  Future<void> _openNotification(Map<String, String> payload) async {
    final router = _ref.read(routerProvider);

    final entityType = payload['entityType'];
    final entityId = payload['entityId'] ?? payload['taskId'];
    final notificationId = payload['notificationId'];

    final direct = routeForEntity(entityType, entityId);
    if (direct != null) {
      router.push(direct);
      return;
    }

    if (notificationId == null) {
      router.push('/notifications');
      return;
    }
    try {
      final notification = await _repository.byId(notificationId);
      final resolved = routeForEntity(
        notification.relatedEntityType,
        notification.relatedEntityId ?? notification.taskId,
      );
      router.push(resolved ?? '/notifications/$notificationId', extra: notification);
    } catch (error) {
      debugPrint('Could not resolve the tapped notification: $error');
      router.push('/notifications');
    }
  }

  void dispose() {
    for (final subscription in _subscriptions) {
      unawaited(subscription.cancel());
    }
    _foregroundNotifier.dispose();
    _service.dispose();
  }
}

final pushServiceProvider = Provider<PushNotificationService>((ref) {
  final service = PushNotificationService();
  ref.onDispose(service.dispose);
  return service;
});

final pushControllerProvider = Provider<PushController>((ref) {
  final controller = PushController(
    ref,
    ref.read(pushServiceProvider),
    ref.read(notificationRepositoryProvider),
    ref.read(preferencesProvider),
  );
  ref.onDispose(controller.dispose);
  return controller;
});

final pushLifecycleProvider = Provider<void>((ref) {
  final status = ref.watch(sessionProvider.select((state) => state.status));
  final controller = ref.read(pushControllerProvider);
  if (status == SessionStatus.authenticated) {
    unawaited(controller.start());
  }
  return;
});
