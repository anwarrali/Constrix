import 'package:shared_preferences/shared_preferences.dart';
import '../constants/storage_keys.dart';

class PreferencesService {
  PreferencesService(this._preferences);
  final SharedPreferences _preferences;

  String? get selectedProjectId =>
      _preferences.getString(StorageKeys.selectedProject);
  Future<void> selectProject(String id) =>
      _preferences.setString(StorageKeys.selectedProject, id);
  Future<void> clearProject() =>
      _preferences.remove(StorageKeys.selectedProject);

  String? get localeCode => _preferences.getString(StorageKeys.locale);

  Future<void> setLocaleCode(String? code) => code == null
      ? _preferences.remove(StorageKeys.locale)
      : _preferences.setString(StorageKeys.locale, code);

  String? get pushDeviceId => _preferences.getString(StorageKeys.pushDeviceId);

  Future<void> setPushDeviceId(String id) =>
      _preferences.setString(StorageKeys.pushDeviceId, id);
}
