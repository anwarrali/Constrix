import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app/app.dart';
import 'app/dependency_injection.dart';
import 'core/push/background_handler.dart';
import 'core/push/firebase_options.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  try {
    if (Firebase.apps.isEmpty) {
      await Firebase.initializeApp(
        options: FirebasePushOptions.currentPlatformOrNull,
      );
    }
    FirebaseMessaging.onBackgroundMessage(firebaseMessagingBackgroundHandler);
  } catch (error) {
    debugPrint('Push notifications unavailable: $error');
  }

  final dependencies = await AppDependencies.create();
  runApp(
    ProviderScope(
      overrides: dependencies.overrides,
      child: const ConstructionFieldApp(),
    ),
  );
}
