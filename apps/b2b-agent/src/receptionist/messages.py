"""In-memory persistence for the offline prototype; no external delivery."""

from copy import deepcopy


class MemoryMessages:
    def __init__(self):
        self.saved = []
        self.tasks = []
        self._receipts = {}

    def save(self, message, operation_id):
        if operation_id not in self._receipts:
            record = deepcopy(message) | {"operation_id": operation_id}
            self.saved.append(record)
            self._receipts[operation_id] = record
        return deepcopy(self._receipts[operation_id])

    def queue_task(self, task):
        self.tasks.append(deepcopy(task))
