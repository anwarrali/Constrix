class AppConfig {
  const AppConfig({
    required this.apiBaseUrl,
    this.appName = 'Constrix',
    this.aiDiagnosticsEnabled = false,
  });

  final String apiBaseUrl;
  final String appName;
  final bool aiDiagnosticsEnabled;

  factory AppConfig.fromEnvironment() => const AppConfig(
    apiBaseUrl: String.fromEnvironment(
      'API_BASE_URL',
      defaultValue: 'http://127.0.0.1:8000/api/v1',
    ),
    aiDiagnosticsEnabled: bool.fromEnvironment(
      'ENABLE_AI_DIAGNOSTICS',
      defaultValue: false,
    ),
  );
}
