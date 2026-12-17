library;

import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:construction_field/services/voice_service.dart';

Uint8List bytesOf(List<int> values) => Uint8List.fromList(values);

Uint8List webm() => bytesOf([0x1A, 0x45, 0xDF, 0xA3, ...List.filled(28, 0)]);
Uint8List mp4() => bytesOf([
  0x00, 0x00, 0x00, 0x20,
  0x66, 0x74, 0x79, 0x70,
  0x4D, 0x34, 0x41, 0x20,
  ...List.filled(20, 0),
]);
Uint8List wav() => bytesOf([
  0x52, 0x49, 0x46, 0x46,
  0x24, 0x00, 0x00, 0x00,
  0x57, 0x41, 0x56, 0x45,
  ...List.filled(20, 0),
]);
Uint8List mp3WithId3() => bytesOf([0x49, 0x44, 0x33, ...List.filled(29, 0)]);
Uint8List mp3FrameSync() => bytesOf([0xFF, 0xFB, ...List.filled(30, 0)]);

void main() {
  group('recorded audio format detection', () {
    test('WebM is recognised by its EBML header', () {
      final format = RecordedAudioFormat.detect(webm());
      expect(format.extension, 'webm');
      expect(format.mimeType, 'audio/webm');
    });

    test('MP4 is recognised by the ftyp box at offset four', () {
      final format = RecordedAudioFormat.detect(mp4());
      expect(format.extension, 'm4a');
      expect(format.mimeType, 'audio/mp4');
    });

    test('WAV requires both the RIFF and WAVE markers', () {
      final format = RecordedAudioFormat.detect(wav());
      expect(format.extension, 'wav');
      expect(format.mimeType, 'audio/wav');
    });

    test('a RIFF container that is not WAVE is not claimed as WAV', () {
      final avi = bytesOf([
        0x52, 0x49, 0x46, 0x46,
        0x24, 0x00, 0x00, 0x00,
        0x41, 0x56, 0x49, 0x20,
        ...List.filled(20, 0),
      ]);
      expect(RecordedAudioFormat.detect(avi).extension, isNot('wav'));
    });

    test('MP3 is recognised from an ID3 tag', () {
      expect(RecordedAudioFormat.detect(mp3WithId3()).extension, 'mp3');
      expect(RecordedAudioFormat.detect(mp3WithId3()).mimeType, 'audio/mpeg');
    });

    test('MP3 is recognised from a bare frame sync', () {
      expect(RecordedAudioFormat.detect(mp3FrameSync()).extension, 'mp3');
    });

    test('every detected format is one the backend accepts', () {
      const allowedExtensions = {'mp3', 'mp4', 'mpeg', 'mpga', 'm4a', 'wav', 'webm'};
      const allowedMimeTypes = {
        'audio/mpeg', 'audio/mp4', 'audio/x-m4a', 'audio/wav',
        'audio/x-wav', 'audio/webm', 'video/mp4', 'video/webm',
      };
      for (final sample in [webm(), mp4(), wav(), mp3WithId3(), mp3FrameSync()]) {
        final format = RecordedAudioFormat.detect(sample);
        expect(allowedExtensions, contains(format.extension));
        expect(allowedMimeTypes, contains(format.mimeType));
      }
    });

    test('a truncated recording never reads past its own buffer', () {
      for (var length = 0; length < 8; length++) {
        expect(
          () => RecordedAudioFormat.detect(bytesOf(List.filled(length, 0))),
          returnsNormally,
        );
      }
    });

    test('an unrecognised container falls back to WebM rather than guessing wildly', () {
      final unknown = bytesOf(List.filled(32, 0x7A));
      final format = RecordedAudioFormat.detect(unknown);
      expect(format.extension, 'webm');
      expect(format.mimeType, 'audio/webm');
    });
  });
}
