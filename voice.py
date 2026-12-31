"""Jarvis's ears: listens to the microphone and turns what you say into text, on this computer."""
import os
import queue
import re
import time
from collections import deque

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

WAKE_WORD = os.getenv("JARVIS_WAKE_WORD", "jarvis").strip().lower()
SPEECH_MODEL = os.getenv("JARVIS_SPEECH_MODEL", "base.en")

RATE = 16_000  # samples per second, what Whisper expects
BLOCK = 0.05  # seconds of audio handled at a time
PRE_ROLL = 0.4  # seconds kept from before speech starts, so first words aren't clipped
START = 0.15  # seconds of sound that count as speech starting
PAUSE = 0.9  # seconds of quiet that end what you were saying
MAX_SPEECH = 30  # seconds before a recording is cut off
MIN_LEVEL = 0.006  # quieter than this is never speech
NOISE_WINDOW = 4  # seconds of recent sound used to judge the background noise
FOLLOW_UP = 8  # seconds to start your request after saying only the wake word

GREETINGS = {"hey", "hi", "hello", "ok", "okay", "yo"}


class VoiceError(Exception):
    """The microphone or speech model can't be used."""


def extract_request(text, wake_word=WAKE_WORD):
    """Return the request in `text`, "" for the wake word alone, or None if not for Jarvis."""
    text = text.strip()
    if not wake_word:
        return text or None
    match = re.search(rf"\b{re.escape(wake_word)}\b", text, re.IGNORECASE)
    if not match:
        return None
    before = re.findall(r"[\w']+", text[:match.start()].lower())
    after = text[match.end():].strip(" ,.!?;:-")
    if all(word in GREETINGS for word in before):  # "Hey Jarvis, what time is it?"
        return text[match.end():].lstrip(" ,.!?;:-") if after else ""
    if not after:  # "What time is it, Jarvis?"
        return text[:match.start()].rstrip(" ,;:-")
    return None  # only mentioned in passing


def extract_answer(text, yes, no, wake_word=WAKE_WORD or "jarvis"):
    """Return True or False for a spoken answer to a yes/no question, or None if it's neither.

    Saying yes takes exactly the wake word and `yes`, so passing talk can't approve anything.
    Saying no is easy on purpose.
    """
    words = re.findall(r"[\w']+", text.lower().replace("\u2019", "'"))
    if words == re.findall(r"[\w']+", f"{wake_word} {yes}".lower()):
        return True
    if {no.lower(), "no", "don't", "stop"} & set(words):
        return False
    return None


class SpeechDetector:
    """Collects audio blocks and hands back a recording each time someone finishes speaking."""

    def __init__(self):
        self.recent_levels = deque(maxlen=round(NOISE_WINDOW / BLOCK))
        self.reset()

    def reset(self):
        """Forget any unfinished recording, but remember how noisy the room is."""
        self.speaking = False
        self.loud = self.quiet = 0
        self.blocks = deque(maxlen=round((PRE_ROLL + START) / BLOCK))

    def _threshold(self):
        """How loud speech must be, judged from the quietest recent moments."""
        if len(self.recent_levels) < 1 / BLOCK:
            return MIN_LEVEL
        return max(MIN_LEVEL, 3 * float(np.percentile(self.recent_levels, 10)))

    def add(self, block):
        """Take one block. Return the finished recording, or None if there isn't one yet."""
        level = float(np.sqrt(np.mean(block**2)))
        self.recent_levels.append(level)
        is_loud = level > self._threshold()
        self.blocks.append(block)

        if not self.speaking:
            self.loud = self.loud + 1 if is_loud else 0
            if self.loud >= round(START / BLOCK):
                self.speaking = True
                self.blocks = deque(self.blocks)  # no length limit from here on
            return None

        self.quiet = 0 if is_loud else self.quiet + 1
        too_long = len(self.blocks) >= MAX_SPEECH / BLOCK
        if self.quiet < round(PAUSE / BLOCK) and not too_long:
            return None
        recording = np.concatenate(self.blocks)
        self.reset()
        return recording


class Ears:
    """Turns audio blocks into what was said, and spots requests for Jarvis in it."""

    def __init__(self):
        self.detector = SpeechDetector()
        self.awake_until = 0.0  # until then, a request doesn't need the wake word
        try:
            self.model = WhisperModel(SPEECH_MODEL, device="cpu", compute_type="int8")
        except Exception as e:  # download, disk and bad-name errors all share no base class
            raise VoiceError(f"Couldn't load speech model '{SPEECH_MODEL}': {e}") from e

    def reset(self):
        self.detector.reset()
        self.awake_until = 0.0

    def transcribe(self, recording):
        segments, _ = self.model.transcribe(
            recording,
            language="en",
            vad_filter=True,  # skips recordings with no actual speech in them
            condition_on_previous_text=False,
            # Teaches Whisper the name. (Its `hotwords` option often dropped the name instead.)
            initial_prompt=f"The assistant is called {WAKE_WORD.title()}." if WAKE_WORD else None,
        )
        return " ".join(s.text.strip() for s in segments).strip()

    def hear(self, block):
        """Take one block. Return what was said if someone just finished speaking, else None."""
        was_speaking = self.detector.speaking
        recording = self.detector.add(block)
        if self.detector.speaking and not was_speaking and time.monotonic() < self.awake_until:
            self.awake_until = float("inf")  # started in time, so let them finish
        return None if recording is None else self.transcribe(recording)

    def request_in(self, text):
        """Return the request in what was said, "" if it was only the wake word, or None."""
        request = extract_request(text)
        if request is None and text and self.awake_until == float("inf"):
            request = text
        self.awake_until = time.monotonic() + FOLLOW_UP if request == "" else 0.0
        return request


class Listener(Ears):
    """Ears on this computer's microphone, for the terminal version."""

    def __init__(self):
        try:
            sd.check_input_settings(samplerate=RATE, channels=1)
        except (sd.PortAudioError, ValueError) as e:
            raise VoiceError(f"No usable microphone: {e}") from e
        super().__init__()

    def listen(self):
        """Wait until someone talks to Jarvis and return their request.

        The microphone is only on while this runs, not while Jarvis is working.
        """
        audio = queue.Queue()
        self.reset()
        silent_blocks = 0
        try:
            with sd.InputStream(
                samplerate=RATE, channels=1, dtype="float32", blocksize=round(RATE * BLOCK),
                callback=lambda data, *_: audio.put(data[:, 0].copy()),
            ):
                while True:
                    block = audio.get(timeout=5)
                    # A blocked microphone delivers pure zeros; a real one always has some noise.
                    if silent_blocks is not None:
                        silent_blocks = silent_blocks + 1 if not block.any() else None
                        if silent_blocks == round(3 / BLOCK):
                            print("(The microphone is silent. Check that it isn't muted and that this "
                                  "app is allowed in System Settings > Privacy & Security > Microphone.)")
                    text = self.hear(block)
                    if text is None:
                        continue
                    request = self.request_in(text)
                    if request:
                        return request
                    if request == "":
                        print("Jarvis: Yes?")
        except queue.Empty:
            raise VoiceError("The microphone stopped sending audio.") from None
        except sd.PortAudioError as e:
            raise VoiceError(f"Microphone problem: {e}") from e
