"""Explicit, bounded system-output observation; no raw audio leaves this call."""
import math
import struct
import sys
import time


def pcm16_metrics(data, *, rate, channels):
    if (type(rate) is not int or not 8000 <= rate <= 192000
            or type(channels) is not int or not 1 <= channels <= 8
            or not isinstance(data, bytes) or not data
            or len(data) % (2 * channels) or len(data) > rate * channels * 2 // 5):
        raise ValueError('INVALID_PCM')
    count = len(data) // 2
    total = peak = clipped = 0
    for (sample,) in struct.iter_unpack('<h', data):
        amplitude = abs(sample)
        total += sample * sample
        peak = max(peak, amplitude)
        clipped += amplitude >= 32767
    return {'rms': math.sqrt(total / count) / 32768,
            'peak': peak / 32768, 'clipped_fraction': clipped / count,
            'frames': count // channels, 'sample_rate': rate, 'channels': channels,
            'sample_duration_ms': count / channels / rate * 1000}


def observe_system_audio(*, authorized, backend=None, clock=time.monotonic, sleep=time.sleep, on_sample=None, on_metrics=None):
    """One ~100 ms PCM window, default speaker mix, not per-app audio.

    authorized is a trusted live predicate for system-wide output capture.
    A new call requires renewed authorization; never start a background loop.
    Native open/close calls can block, so the polling timeout is not a hard deadline.
    """
    def allowed():
        try:
            return callable(authorized) and authorized() is True
        except Exception:
            return False

    def receipt(status, **extra):
        return {'schema': 'brainnet.audio.system_output.v1', 'status': status,
                'source': 'WASAPI_DEFAULT_OUTPUT_MIX', 'clock': 'monotonic_session',
                'action_authorized': False, 'requires_revalidation': True,
                'llm_calls': 0, **extra}

    if not allowed():
        return receipt('AUTHORIZATION_REQUIRED')
    if backend is None:
        if sys.platform != 'win32':
            return receipt('UNAVAILABLE')
        try:
            import pyaudiowpatch as backend
        except ImportError:
            return receipt('BACKEND_UNAVAILABLE')
    try:
        with backend.PyAudio() as audio:
            device = audio.get_default_wasapi_loopback()
            rate = int(device['defaultSampleRate'])
            channels = int(device['maxInputChannels'])
            if (device.get('isLoopbackDevice') is not True or not 8000 <= rate <= 192000
                    or not 1 <= channels <= 8):
                return receipt('UNSUPPORTED_DEVICE')
            frames = rate // 10
            if not allowed():
                return receipt('AUTHORIZATION_REQUIRED')
            with audio.open(format=backend.paInt16, channels=channels, rate=rate,
                            input=True, input_device_index=device['index'],
                            frames_per_buffer=frames) as stream:
                started = clock()
                data = None
                for _ in range(50):
                    if not allowed():
                        return receipt('AUTHORIZATION_REQUIRED')
                    if clock() - started >= .5:
                        break
                    if stream.get_read_available() >= frames:
                        if not allowed():
                            return receipt('AUTHORIZATION_REQUIRED')
                        data = stream.read(frames)
                        ended = clock()
                        break
                    sleep(.01)
                if data is None:
                    return receipt('NO_DATA')
                if not allowed():
                    return receipt('AUTHORIZATION_REQUIRED')
                if len(data) != frames * channels * 2:
                    return receipt('INCOMPLETE_SAMPLE')
                metrics = pcm16_metrics(data, rate=rate, channels=channels)
                del data
        if not allowed():
            return receipt('AUTHORIZATION_REQUIRED')
        if on_sample is not None:
            try:on_sample('audio_output','OBSERVED',started,ended)
            except Exception:pass
        if on_metrics is not None:
            try:on_metrics('audio_output','OBSERVED',started,ended,metrics=dict(metrics))
            except Exception:pass
        return receipt('OBSERVED', started=started, ended=ended, metrics=metrics,
                       timing_basis='HOST_POLL_AND_READ_NOT_DEVICE_TIMESTAMP')
    except Exception:
        return receipt('CAPTURE_UNAVAILABLE')
