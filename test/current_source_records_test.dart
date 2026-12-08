import 'package:duanju_app/local_store.dart';
import 'package:duanju_app/models.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/fakes.dart';
import 'support/source_fixture.dart';

Future<void> _saveRecords(LocalStore store, List<Drama> dramas) async {
  for (final (index, item) in dramas.indexed) {
    await store.toggleFavorite(item);
    await store.saveWatch(
      WatchEntry(
        drama: item,
        episode: 1,
        position: 10,
        duration: 100,
        updatedAt: DateTime(2026, 12, 8, 0, index),
      ),
    );
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(installSourceFixture);

  test(
    'switching sources isolates records even within the same module',
    () async {
      final store = await openStore();
      final first = drama('1', source: 'huangguo-video');
      final other = drama('1', source: 'huangguoai');
      final latest = drama('2', source: 'huangguo-video');
      await _saveRecords(store, [first, other, latest]);

      await store.setSource('huangguo-video');
      expect(store.currentSourceFavorites.map((item) => item.id), [
        latest.id,
        first.id,
      ]);
      expect(store.currentSourceHistory.map((entry) => entry.drama.id), [
        latest.id,
        first.id,
      ]);

      await store.setSource('huangguoai');
      expect(store.currentSourceFavorites.single.id, other.id);
      expect(store.currentSourceHistory.single.drama.id, other.id);
      await store.setSource('hongguo');
      expect(store.currentSourceFavorites, isEmpty);
      expect(store.currentSourceHistory, isEmpty);
      expect(store.favorites, hasLength(3));
      expect(store.history, hasLength(3));
    },
    skip: !allSourcesEnabled,
  );

  test('bulk removal preserves records from other sources', () async {
    final store = await openStore();
    final current = drama('1');
    final other = drama('1', source: 'huangguo-video');
    await _saveRecords(store, [current, other]);
    await store.setSource('hongguo');
    await store.removeFavorites({
      for (final item in store.currentSourceFavorites) item.id,
    });
    await store.removeHistory({
      for (final entry in store.currentSourceHistory) entry.drama.id,
    });

    expect(store.currentSourceFavorites, isEmpty);
    expect(store.currentSourceHistory, isEmpty);
    await store.setSource('huangguo-video');
    expect(store.currentSourceFavorites.single.id, other.id);
    expect(store.currentSourceHistory.single.drama.id, other.id);
  }, skip: !allSourcesEnabled);

  test('no available source exposes no records', () async {
    final store = await openStore();
    await _saveRecords(store, [drama('1')]);
    for (final site in store.sources) {
      await store.setSourceEnabled(site.id, false);
    }
    expect(store.source, isEmpty);
    expect(store.currentSourceFavorites, isEmpty);
    expect(store.currentSourceHistory, isEmpty);
  });
}
