import 'dart:convert';

import 'app_language.dart';
import 'catalog_sort.dart';
import 'models.dart';

const webDavMaxRecentSearches = 100;
const webDavMaxSearchRunes = 80;
const maxSearchSources = 200;

String recentSearchKey(String query, {String source = hongguoSourceId}) {
  final normalized = normalizedSearchText(query);
  final key = normalized.isNotEmpty ? normalized : query.trim();
  return source == hongguoSourceId ? key : jsonEncode([source, key]);
}

List<String> decodeRecentSearches(Object? raw) {
  if (raw == null) return [];
  if (raw is! List || raw.length > webDavMaxRecentSearches) {
    throw FormatException(tr('云端搜索记录无效'));
  }
  return [
    for (final row in raw)
      if (row is String &&
          row.trim().isNotEmpty &&
          row.trim().runes.length <= webDavMaxSearchRunes)
        row.trim()
      else
        throw FormatException(tr('云端搜索记录无效')),
  ];
}

Map<String, List<String>> decodeSearchesBySource(Object? raw) {
  if (raw == null) return {};
  if (raw is! Map || raw.length > maxSearchSources) {
    throw FormatException(tr('云端搜索记录无效'));
  }
  final result = <String, List<String>>{};
  for (final entry in raw.entries) {
    if (entry.key is! String ||
        (entry.key as String).isEmpty ||
        (entry.key as String).length > 256 ||
        entry.key == hongguoSourceId) {
      throw FormatException(tr('云端搜索记录无效'));
    }
    result[entry.key as String] = decodeRecentSearches(entry.value);
  }
  return result;
}

typedef SourceSearch = ({String source, String query});

Iterable<SourceSearch> sourceSearches(
  List<String> legacy,
  Map<String, List<String>> bySource,
) sync* {
  for (final query in legacy) {
    yield (source: hongguoSourceId, query: query);
  }
  for (final entry in bySource.entries) {
    for (final query in entry.value) {
      yield (source: entry.key, query: query);
    }
  }
}

Map<String, ({String source, String query, int updatedAt})> indexedSearches(
  List<String> legacy,
  Map<String, List<String>> bySource,
  Map<String, int> updated,
) {
  final rows = sourceSearches(legacy, bySource).toList();
  final result = <String, ({String source, String query, int updatedAt})>{};
  for (final (index, row) in rows.indexed) {
    final query = row.query.trim();
    if (query.isEmpty || query.runes.length > webDavMaxSearchRunes) continue;
    final key = recentSearchKey(query, source: row.source);
    result.putIfAbsent(
      key,
      () => (
        source: row.source,
        query: query,
        updatedAt: updated[key] ?? (rows.length - index),
      ),
    );
  }
  return result;
}
