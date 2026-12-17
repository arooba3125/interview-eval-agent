"""Speaking-style measurements: pace (words per minute), long pauses, filler words, volume change, pitch variation.

See delivery.py for the measurements and their thresholds, and pitch.py for the pitch tracker.
"""
from ie_models.common.types import DeliveryReport, Observation, Transcript  # load DeliveryReport, Observation, Transcript from our own "types" file


def analyze(audio_bytes: bytes, transcript: Transcript) -> DeliveryReport:  # measure a recording
    """Decode the recording and measure delivery against its transcript."""
    from ie_models.speech_to_text.transcriber import decode  # load decode from our own "transcriber" file
    from ie_models.vocal_analysis.delivery import measure_delivery  # load measure_delivery from our own "delivery" file

    return measure_delivery(decode(audio_bytes), transcript)  # decode it and measure


def to_observations(report: DeliveryReport) -> list[Observation]:  # turn measurements into observations
    """Measured values only, as neutral observations."""
    return [Observation(m.signal, m.value, m.note) for m in report.metrics if m.status == "measured"]  # only those that were really measured
