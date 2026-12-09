import 'dart:convert';

import 'package:duanju_app/local_store.dart';
import 'package:duanju_app/webdav_sync_data.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/fakes.dart';
import 'support/source_fixture.dart';

Future<LocalStore> _open() => openStore({}, null, temporaryFiles());

SyncSnapshot _snapshot({
  List<String> legacy = const [],
  Map<String, List<String>> sources = const {},
  SyncMeta meta = const SyncMeta(),
}) => SyncSnapshot(
  history: const [],
  favorites: const [],
  followStates: const {},
  recentSearches: legacy,
  recentSearchesBySource: sources,
  meta: meta,
);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('source selection, deduplication and removal stay isolated', () async {
    installSourceFixture();
    final store = await _open();
    await store.rememberSearch('旧记录');
    await store.rememberSearch('Ａ B', sourceId: 'huangguo-video');
    await store.rememberSearch('ab', sourceId: 'huangguo-video');
    await store.rememberSearch('ab', sourceId: 'huangguoai');
    await store.setSource('huangguo-video');
    expect(store.recentSearches, ['ab']);
    await store.forgetSearch('ab');
    expect(store.recentSearches, isEmpty);
    expect(store.recentSearchesFor('huangguoai'), ['ab']);
    expect(store.recentSearchesFor('hongguo'), ['旧记录']);
    final restarted = await restartStore(store);
    expect(restarted.recentSearches, isEmpty);
    expect(restarted.recentSearchesFor('huangguoai'), ['ab']);
    expect(restarted.recentSearchesFor('hongguo'), ['旧记录']);
  });

  test('queued writes keep the source captured at invocation', () async {
    installSourceFixture();
    final store = await _open();
    final switched = store.setSource('huangguoai');
    final remembered = store.rememberSearch('红果记录');
    await switched;
    await remembered;
    expect(store.recentSearchesFor('hongguo'), ['红果记录']);
    expect(store.recentSearches, isEmpty);
  });

  test('each source keeps 100 entries across backup and sync', () async {
    final store = await _open();
    for (var i = 0; i < 105; i++) {
      await store.rememberSearch('关键词$i', sourceId: 'hongguo');
      await store.rememberSearch('关键词$i', sourceId: 'huangguoai');
    }
    final backup = await store.exportBackup();
    await store.clearRecentSearches(sourceId: 'huangguoai');
    expect(store.recentSearchesFor('hongguo').length, 100);
    await store.importBackup(backup);
    final restarted = await restartStore(store);
    for (final source in ['hongguo', 'huangguoai']) {
      expect(restarted.recentSearchesFor(source).length, 100);
      expect(restarted.recentSearchesFor(source).first, '关键词104');
      expect(restarted.recentSearchesFor(source).last, '关键词5');
    }
    final decoded = SyncSnapshot.decode(
      (await restarted.exportSyncSnapshot()).encode(),
    );
    final target = await _open();
    await target.applySyncSnapshot(decoded, epoch: target.profileEpoch);
    expect(target.recentSearchesFor('hongguo').length, 100);
    expect(target.recentSearchesFor('huangguoai').length, 100);
  });

  test('legacy backup and cloud searches belong only to hongguo', () async {
    final store = await _open();
    final backup = jsonDecode(await store.exportBackup()) as Map;
    final library = (backup['libraries'] as Map)['default'] as Map;
    library.remove('recentSearchesBySource');
    library['recentSearches'] = ['旧记录'];
    await store.importBackup(jsonEncode(backup));
    expect(store.recentSearchesFor('hongguo'), ['旧记录']);
    expect(store.recentSearchesFor('huangguoai'), isEmpty);
    final cloud = jsonDecode(_snapshot(legacy: ['云端旧记录']).encode()) as Map;
    cloud.remove('recentSearchesBySource');
    final decoded = SyncSnapshot.decode(jsonEncode(cloud));
    expect(decoded.recentSearches, ['云端旧记录']);
    expect(decoded.recentSearchesBySource, isEmpty);
  });

  test(
    'source clears survive merging stale devices and allow new searches',
    () async {
      final store = await _open();
      await store.rememberSearch('同名', sourceId: 'hongguo');
      await store.rememberSearch('同名', sourceId: 'huangguoai');
      final stale = await store.exportSyncSnapshot();
      await store.clearRecentSearches(sourceId: 'huangguoai');
      final cleared = SyncSnapshot.decode(
        (await store.exportSyncSnapshot()).encode(),
      );
      final merged = mergeSyncSnapshots(cleared, stale).merged;
      expect(merged.recentSearches, ['同名']);
      expect(merged.recentSearchesBySource['huangguoai'], isNull);
      await store.rememberSearch('同名', sourceId: 'huangguoai');
      final fresh = mergeSyncSnapshots(
        await store.exportSyncSnapshot(),
        cleared,
      ).merged;
      expect(fresh.recentSearchesBySource['huangguoai'], ['同名']);
      await store.clearRecentSearches(sourceId: 'hongguo');
      final redCleared = mergeSyncSnapshots(
        await store.exportSyncSnapshot(),
        fresh,
      ).merged;
      expect(redCleared.recentSearches, isEmpty);
      expect(redCleared.recentSearchesBySource['huangguoai'], ['同名']);
    },
  );

  test('clears remove unseen older searches only for the same source', () {
    final local = _snapshot(
      meta: const SyncMeta(searchClearedAtBySource: {'huangguoai': 200}),
    );
    final remote = _snapshot(
      legacy: ['保留'],
      sources: {
        'huangguoai': ['移除'],
        'huangguo-video': ['保留'],
      },
      meta: SyncMeta(
        searchUpdatedAt: {
          recentSearchKey('保留'): 100,
          recentSearchKey('移除', source: 'huangguoai'): 100,
          recentSearchKey('保留', source: 'huangguo-video'): 100,
        },
      ),
    );
    final merged = mergeSyncSnapshots(local, remote).merged;
    expect(merged.recentSearches, ['保留']);
    expect(merged.recentSearchesBySource, {
      'huangguo-video': ['保留'],
    });
  });

  test(
    'a later hongguo clear preserves other source deletion markers',
    () async {
      final store = await _open();
      await store.rememberSearch('同名', sourceId: 'huangguoai');
      final stale = await store.exportSyncSnapshot();
      await store.forgetSearch('同名', sourceId: 'huangguoai');
      await store.clearRecentSearches(sourceId: 'hongguo');
      final merged = mergeSyncSnapshots(
        await store.exportSyncSnapshot(),
        stale,
      ).merged;
      expect(merged.recentSearchesBySource, isEmpty);
    },
  );

  test('sync enforces the history limit separately for every source', () {
    final local = _snapshot(
      legacy: [for (var i = 0; i < 60; i++) '甲$i'],
      sources: {
        'huangguoai': [for (var i = 0; i < 60; i++) '甲$i'],
      },
    );
    final remote = _snapshot(
      legacy: [for (var i = 0; i < 60; i++) '乙$i'],
      sources: {
        'huangguoai': [for (var i = 0; i < 60; i++) '乙$i'],
      },
    );
    final merged = mergeSyncSnapshots(local, remote).merged;
    expect(merged.recentSearches.length, 100);
    expect(merged.recentSearchesBySource['huangguoai']!.length, 100);
    final repeated = mergeSyncSnapshots(merged, merged);
    expect(repeated.localChanged, isFalse);
    expect(repeated.remoteChanged, isFalse);
  });

  test('backup and sync reject oversized source histories', () async {
    final store = await _open();
    final invalid = {
      'huangguoai': [for (var i = 0; i <= 100; i++) '词$i'],
    };
    final backup = jsonDecode(await store.exportBackup()) as Map;
    final library = (backup['libraries'] as Map)['default'] as Map;
    library['recentSearchesBySource'] = invalid;
    await expectLater(
      store.importBackup(jsonEncode(backup)),
      throwsFormatException,
    );
    final cloud = jsonDecode(_snapshot().encode()) as Map;
    cloud['recentSearchesBySource'] = invalid;
    expect(() => SyncSnapshot.decode(jsonEncode(cloud)), throwsFormatException);
  });
}
