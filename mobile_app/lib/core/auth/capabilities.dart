import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/dependency_injection.dart';
import '../constants/api_endpoints.dart';
import '../network/api_client.dart';

class Capabilities {
  const Capabilities(this._codes, {this.isReady = true});

  const Capabilities.pending() : this(const <String>{}, isReady: false);

  final Set<String> _codes;
  final bool isReady;

  bool has(String code) => !isReady || _codes.contains(code);

  bool hasAny(Iterable<String> codes) =>
      !isReady || codes.any(_codes.contains);

  Set<String> get codes => Set.unmodifiable(_codes);
}

class CapabilityRepository {
  const CapabilityRepository(this._client);

  final ApiClient _client;

  Future<Capabilities> fetch({String? projectId}) async {
    final response = await _client.get<List<dynamic>>(
      ApiEndpoints.myPermissions,
      query: projectId == null ? null : {'project_id': projectId},
    );
    return Capabilities(response.map((item) => '$item').toSet());
  }
}

final capabilityRepositoryProvider = Provider<CapabilityRepository>(
  (ref) => CapabilityRepository(ref.watch(apiClientProvider)),
);

final capabilitiesProvider =
    FutureProvider.family<Capabilities, String?>((ref, projectId) async {
  return ref.watch(capabilityRepositoryProvider).fetch(projectId: projectId);
});

Capabilities capabilitiesOf(WidgetRef ref, {String? projectId}) =>
    _fold(ref.watch(capabilitiesProvider(projectId)));

Capabilities capabilitiesFrom(Ref ref, {String? projectId}) =>
    _fold(ref.watch(capabilitiesProvider(projectId)));

Capabilities readCapabilities(WidgetRef ref, {String? projectId}) =>
    _fold(ref.read(capabilitiesProvider(projectId)));

Capabilities _fold(AsyncValue<Capabilities> value) => value.maybeWhen(
      data: (resolved) => resolved,
      orElse: () => const Capabilities.pending(),
    );
