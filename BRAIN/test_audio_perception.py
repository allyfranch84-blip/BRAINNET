import struct
import unittest
from unittest.mock import MagicMock
from audio_perception import observe_system_audio, pcm16_metrics


class TestAudioPerception(unittest.TestCase):
    def setUp(self):
        self.backend = MagicMock()
        self.audio = self.backend.PyAudio.return_value.__enter__.return_value
        self.audio.get_default_wasapi_loopback.return_value = {
            'index': 3, 'defaultSampleRate': 8000, 'maxInputChannels': 2,
            'isLoopbackDevice': True}
        self.stream = self.audio.open.return_value.__enter__.return_value
        self.stream.get_read_available.return_value = 800
        self.stream.read.return_value = b'\x00' * 3200
        self.now = 10.0
        self.permission = True

    def observe(self):
        return observe_system_audio(authorized=lambda: self.permission,
                                    backend=self.backend, clock=lambda: self.now,
                                    sleep=lambda dt: setattr(self, 'now', self.now + dt))

    def test_denied_never_opens(self):
        self.permission = False
        self.assertEqual(self.observe()['status'], 'AUTHORIZATION_REQUIRED')
        self.backend.PyAudio.assert_not_called()

    def test_silent_pcm_is_observed(self):
        r = self.observe()
        self.assertEqual(r['status'], 'OBSERVED')
        self.assertEqual(r['metrics']['rms'], 0)
        self.assertEqual(r['metrics']['sample_duration_ms'], 100)
        self.assertFalse(r['action_authorized'])
        self.assertNotIn('data', r)
        self.stream.read.assert_called_once_with(800)
        self.audio.open.return_value.__exit__.assert_called_once()

    def test_nonzero_pcm(self):
        m = pcm16_metrics(struct.pack('<4h', 16384, -16384, 16384, -16384),
                          rate=8000, channels=2)
        self.assertEqual(m['rms'], .5)
        self.assertEqual(m['peak'], .5)

    def test_no_data_is_not_silence(self):
        self.stream.get_read_available.return_value = 0
        self.assertEqual(self.observe()['status'], 'NO_DATA')
        self.stream.read.assert_not_called()
        self.audio.open.return_value.__exit__.assert_called_once()

    def test_revoked_during_read_discards_metrics(self):
        def read(frames):
            self.permission = False
            return b'\x00' * 3200
        self.stream.read.side_effect = read
        r = self.observe()
        self.assertEqual(r['status'], 'AUTHORIZATION_REQUIRED')
        self.assertNotIn('metrics', r)
        self.audio.open.return_value.__exit__.assert_called_once()

    def test_no_microphone_fallback(self):
        self.audio.get_default_wasapi_loopback.return_value['isLoopbackDevice'] = False
        self.assertEqual(self.observe()['status'], 'UNSUPPORTED_DEVICE')
        self.audio.open.assert_not_called()

    def test_incomplete_and_capture_error(self):
        self.stream.read.return_value = b'\x00'
        self.assertEqual(self.observe()['status'], 'INCOMPLETE_SAMPLE')
        self.stream.read.side_effect = OSError('private device')
        self.assertEqual(self.observe()['status'], 'CAPTURE_UNAVAILABLE')

    def test_metrics_callback_only_when_authorized(self):
        cb=MagicMock()
        result=observe_system_audio(authorized=lambda: self.permission,backend=self.backend,
                                    clock=lambda: self.now,on_metrics=cb)
        self.assertEqual(result["status"],"OBSERVED")
        self.assertEqual(cb.call_args.kwargs["metrics"]["rms"],0)
        self.permission=False
        cb.reset_mock()
        observe_system_audio(authorized=lambda: self.permission,backend=self.backend,
                             clock=lambda: self.now,on_metrics=cb)
        cb.assert_not_called()

    def test_invalid_pcm(self):
        for data in (b'', b'\x00', b'\x00' * 4000):
            with self.assertRaises(ValueError):
                pcm16_metrics(data, rate=8000, channels=1)


if __name__ == '__main__':
    unittest.main()
