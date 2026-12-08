import 'package:flutter/material.dart';

import '../theme/motion.dart';

class PlayerCenterControl extends StatelessWidget {
  const PlayerCenterControl({
    super.key,
    required this.shown,
    required this.paused,
  });

  final bool shown;
  final bool paused;

  @override
  Widget build(BuildContext context) => Center(
    child: IgnorePointer(
      child: AnimatedOpacity(
        opacity: shown ? 1 : 0,
        duration: Motion.of(context, Motion.short),
        curve: Motion.standard,
        child: AnimatedScale(
          scale: shown ? 1 : .8,
          duration: Motion.of(context, Motion.short),
          curve: Motion.enter,
          child: Container(
            width: 72,
            height: 72,
            decoration: BoxDecoration(
              color: Colors.black.withValues(alpha: .35),
              shape: BoxShape.circle,
            ),
            child: Icon(
              paused ? Icons.play_arrow_rounded : Icons.pause_rounded,
              size: 44,
              color: Colors.white.withValues(alpha: .9),
            ),
          ),
        ),
      ),
    ),
  );
}
