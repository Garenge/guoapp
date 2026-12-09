import 'dart:async';

import 'diary_service.dart';

class PlaybackDiagnostics {
  PlaybackDiagnostics(String detail, this.snapshot) {
    event('begin $detail ${snapshot()}');
    _timer = Timer.periodic(const Duration(seconds: 10), (timer) {
      event('waiting ${snapshot()}');
      if (timer.tick >= 6) {
        event('waiting_snapshot_limit');
        timer.cancel();
      }
    });
  }

  static int _sequence = 0;
  final String id = '${DateTime.now().millisecondsSinceEpoch}-${++_sequence}';
  final String Function() snapshot;
  final Stopwatch _clock = Stopwatch()..start();
  late final Timer _timer;
  String _phase = 'begin';
  int _phaseAt = 0;
  bool _finished = false;

  bool get awaitingProgress => !_finished && _phase == 'first_progress';

  void event(String detail) {
    if (_finished) return;
    DiaryService.add(
      '[Play] playback_diagnostics.dart PlaybackDiagnostics '
      'transition=$id elapsed_ms=${_clock.elapsedMilliseconds} '
      'phase=$_phase phase_ms=${_clock.elapsedMilliseconds - _phaseAt} $detail',
    );
  }

  void phase(String name, [String detail = '']) {
    final previous = _phase;
    final elapsed = _clock.elapsedMilliseconds - _phaseAt;
    _phase = name;
    _phaseAt = _clock.elapsedMilliseconds;
    event('phase_begin previous=$previous previous_ms=$elapsed $detail');
  }

  Future<T> measure<T>(String name, Future<T> Function() operation) async {
    phase(name);
    try {
      final result = await operation();
      event('step_done');
      return result;
    } catch (error) {
      event('step_failed type=${error.runtimeType}');
      rethrow;
    }
  }

  void finish(String reason) {
    if (_finished) return;
    event('end reason=$reason ${snapshot()}');
    _finished = true;
    _timer.cancel();
    _clock.stop();
  }
}
