import 'package:dio/dio.dart';

enum NetworkFailure { offline, timeout, badResponse, unknown }

class NetworkException implements Exception {
  const NetworkException(
    this.detail, {
    this.statusCode,
    this.failure = NetworkFailure.unknown,
  });

  final String? detail;

  final int? statusCode;
  final NetworkFailure failure;

  bool get isOffline => failure == NetworkFailure.offline;

  @override
  String toString() => detail ?? 'NetworkException($failure, $statusCode)';

  factory NetworkException.fromDio(DioException error) {
    final data = error.response?.data;
    final detail = data is Map ? data['detail'] : null;
    return NetworkException(
      detail is String ? detail : null,
      statusCode: error.response?.statusCode,
      failure: switch (error.type) {
        DioExceptionType.connectionError => NetworkFailure.offline,
        DioExceptionType.connectionTimeout ||
        DioExceptionType.sendTimeout ||
        DioExceptionType.receiveTimeout => NetworkFailure.timeout,
        DioExceptionType.badResponse => NetworkFailure.badResponse,
        _ => NetworkFailure.unknown,
      },
    );
  }
}
