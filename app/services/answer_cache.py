"""Remembers recent answers so a repeated question does not call the LLM again."""
import threading
from collections import OrderedDict


class AnswerCache:
    def __init__(self, max_items: int = 200):
        self.max_items = max_items
        self._items = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)   # mark as recently used
                return self._items[key]
            return None

    def put(self, key, value) -> None:
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            if len(self._items) > self.max_items:
                self._items.popitem(last=False)   # remove the oldest
