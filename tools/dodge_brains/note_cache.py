"""Ask a slow reader about each note once, in the background, without ever waiting for it.

    from note_cache import NoteCache
    from note_rule import read_note          # your function from M10 step 6a
    notes = NoteCache(read_note)

    def decide(state):
        rule = notes.get(state.get("note"))  # None while there is no note or no answer yet
        ...

get(text) returns at once: the answer of read_note(text) once it has arrived, otherwise None.
The first get() of a new text starts read_note(text) in a background thread; an error in
read_note is stored as None, so the brain keeps the normal rule. notes.status(text) says
"no note", "asking", "answered" or "failed" (useful for last_info).
"""
import threading


class NoteCache:
    def __init__(self, read_fn):
        self.read_fn = read_fn
        self.answers = {}      # text -> answer (or None after an error)
        self.failed = set()
        self.started = set()
        self.lock = threading.Lock()

    def _ask(self, text):
        try:
            answer = self.read_fn(text)
        except Exception:
            answer = None
            with self.lock:
                self.failed.add(text)
        with self.lock:
            self.answers[text] = answer

    def get(self, text):
        if not text:
            return None
        with self.lock:
            if text in self.answers:
                return self.answers[text]
            if text in self.started:
                return None
            self.started.add(text)
        threading.Thread(target=self._ask, args=(text,), daemon=True).start()
        return None

    def status(self, text):
        if not text:
            return "no note"
        with self.lock:
            if text in self.failed:
                return "failed"
            if text in self.answers:
                return "answered"
            return "asking" if text in self.started else "not asked"
