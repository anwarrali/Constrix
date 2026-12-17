import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../core/push/firebase_options.dart';

class PushNotificationService {
  PushNotificationService();

  static const androidChannelId = 'Constrix_default';

  static const AndroidNotificationChannel _channel = AndroidNotificationChannel(
    androidChannelId,
    'Project notifications',
    description: 'Task assignments, reviews, reports and deadlines.',
    importance: Importance.high,
  );

  final _localNotifications = FlutterLocalNotificationsPlugin();
  final _messageController = StreamController<Map<String, String>>.broadcast();
  final _tapController = StreamController<Map<String, String>>.broadcast();

  FirebaseMessaging? _messaging;
  bool _available = false;

  bool get isAvailable => _available;

  Stream<Map<String, String>> get onMessage => _messageController.stream;

  Stream<Map<String, String>> get onNotificationTap => _tapController.stream;

  Future<bool> initialize() async {
    try {
      final options = FirebasePushOptions.currentPlatformOrNull;
      if (Firebase.apps.isEmpty) {
        await Firebase.initializeApp(options: options);
      }
    } catch (error) {
      debugPrint('Push unavailable: Firebase could not initialize ($error)');
      return false;
    }

    final messaging = FirebaseMessaging.instance;
    _messaging = messaging;

    final settings = await messaging.requestPermission(
      alert: true,
      badge: true,
      sound: true,
    );
    final granted =
        settings.authorizationStatus == AuthorizationStatus.authorized ||
        settings.authorizationStatus == AuthorizationStatus.provisional;
    if (!granted) {
      debugPrint('Push unavailable: notification permission was not granted');
      return false;
    }

    await _configureLocalNotifications();

    await messaging.setForegroundNotificationPresentationOptions(
      alert: true,
      badge: true,
      sound: true,
    );

    FirebaseMessaging.onMessage.listen(_handleForegroundMessage);
    FirebaseMessaging.onMessageOpenedApp.listen(
      (message) => _tapController.add(_payloadOf(message)),
    );

    final initialMessage = await messaging.getInitialMessage();
    if (initialMessage != null) {
      _tapController.add(_payloadOf(initialMessage));
    }

    _available = true;
    return true;
  }

  Future<void> _configureLocalNotifications() async {
    await _localNotifications.initialize(
      const InitializationSettings(
        android: AndroidInitializationSettings('@mipmap/ic_launcher'),
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestBadgePermission: false,
          requestSoundPermission: false,
        ),
      ),
      onDidReceiveNotificationResponse: (response) {
        final payload = response.payload;
        if (payload != null && payload.isNotEmpty) {
          _tapController.add(_decodePayload(payload));
        }
      },
    );

    await _localNotifications
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >()
        ?.createNotificationChannel(_channel);
  }

  void _handleForegroundMessage(RemoteMessage message) {
    final payload = _payloadOf(message);
    _messageController.add(payload);
    unawaited(_showLocalNotification(message, payload));
  }

  Future<void> _showLocalNotification(
    RemoteMessage message,
    Map<String, String> payload,
  ) async {
    final notification = message.notification;
    final title = notification?.title ?? payload['title'];
    final body = notification?.body ?? payload['body'];
    if (title == null || title.isEmpty) return;

    await _localNotifications.show(
      (payload['notificationId'] ?? title).hashCode,
      title,
      body,
      NotificationDetails(
        android: AndroidNotificationDetails(
          _channel.id,
          _channel.name,
          channelDescription: _channel.description,
          importance: Importance.high,
          priority: Priority.high,
        ),
        iOS: const DarwinNotificationDetails(),
      ),
      payload: _encodePayload(payload),
    );
  }

  Future<String?> currentToken() async {
    if (!_available) return null;
    try {
      return await _messaging?.getToken();
    } catch (error) {
      debugPrint('Could not read the FCM token: $error');
      return null;
    }
  }

  Stream<String> get onTokenRefresh =>
      _messaging?.onTokenRefresh ?? const Stream<String>.empty();

  Future<void> deleteToken() async {
    try {
      await _messaging?.deleteToken();
    } catch (error) {
      debugPrint('Could not delete the FCM token: $error');
    }
  }

  Map<String, String> _payloadOf(RemoteMessage message) {
    final payload = <String, String>{
      for (final entry in message.data.entries) entry.key: '${entry.value}',
    };
    final notification = message.notification;
    if (notification != null) {
      payload.putIfAbsent('title', () => notification.title ?? '');
      payload.putIfAbsent('body', () => notification.body ?? '');
    }
    return payload;
  }

  String _encodePayload(Map<String, String> payload) =>
      payload.entries.map((entry) => '${entry.key}=${entry.value}').join('&');

  Map<String, String> _decodePayload(String raw) {
    final result = <String, String>{};
    for (final pair in raw.split('&')) {
      final index = pair.indexOf('=');
      if (index > 0) {
        result[pair.substring(0, index)] = pair.substring(index + 1);
      }
    }
    return result;
  }

  void dispose() {
    _messageController.close();
    _tapController.close();
  }
}
