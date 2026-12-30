from datetime import date, timedelta


class Stack:
    def __init__(self, max_size=None):
        self._items = []
        self.max_size = max_size

    def push(self, item):
        if self.max_size is not None and len(self._items) >= self.max_size:
            self._items.pop(0)
        self._items.append(item)

    def pop(self):
        if self.is_empty():
            raise IndexError("pop from an empty stack")
        return self._items.pop()

    def peek(self):
        if self.is_empty():
            raise IndexError("peek at an empty stack")
        return self._items[-1]

    def is_empty(self):
        return len(self._items) == 0

    def __len__(self):
        return len(self._items)


class _QueueNode:
    __slots__ = ("value", "next")

    def __init__(self, value):
        self.value = value
        self.next = None


class Queue:
    def __init__(self, items=None):
        self.front = None
        self.rear = None
        self._size = 0
        for item in items or []:
            self.enqueue(item)

    def enqueue(self, value):
        node = _QueueNode(value)
        if self.rear is None:
            self.front = self.rear = node
        else:
            self.rear.next = node
            self.rear = node
        self._size += 1

    def dequeue(self):
        if self.front is None:
            raise IndexError("dequeue from an empty queue")
        value = self.front.value
        self.front = self.front.next
        if self.front is None:
            self.rear = None
        self._size -= 1
        return value

    def peek(self):
        if self.front is None:
            raise IndexError("peek at an empty queue")
        return self.front.value

    def remove(self, value):
        previous, current = None, self.front
        while current is not None:
            if current.value == value:
                if previous is None:
                    self.front = current.next
                else:
                    previous.next = current.next
                if current is self.rear:
                    self.rear = previous
                self._size -= 1
                return True
            previous, current = current, current.next
        return False

    def is_empty(self):
        return self.front is None

    def __len__(self):
        return self._size

    def __iter__(self):
        current = self.front
        while current is not None:
            yield current.value
            current = current.next

    def __contains__(self, value):
        return any(item == value for item in self)


class JournalNode:
    __slots__ = ("entry", "next")

    def __init__(self, entry, next_node=None):
        self.entry = entry
        self.next = next_node


class JournalLinkedList:
    def __init__(self):
        self.head = None
        self._size = 0

    @staticmethod
    def _is_newer(a, b):
        return (a["updated_at"], a["id"]) > (b["updated_at"], b["id"])

    def insert_sorted(self, entry):
        node = JournalNode(entry)
        if self.head is None or self._is_newer(entry, self.head.entry):
            node.next = self.head
            self.head = node
        else:
            current = self.head
            while current.next is not None and self._is_newer(current.next.entry, entry):
                current = current.next
            node.next = current.next
            current.next = node
        self._size += 1
        return node

    def delete(self, entry_id):
        previous, current = None, self.head
        while current is not None:
            if current.entry["id"] == entry_id:
                if previous is None:
                    self.head = current.next
                else:
                    previous.next = current.next
                self._size -= 1
                return current.entry
            previous, current = current, current.next
        return None

    def find(self, entry_id):
        current = self.head
        while current is not None:
            if current.entry["id"] == entry_id:
                return current.entry
            current = current.next
        return None

    def replace(self, entry):
        self.delete(entry["id"])
        self.insert_sorted(entry)

    def search(self, keyword):
        keyword = (keyword or "").strip().lower()
        results = []
        current = self.head
        while current is not None:
            entry = current.entry
            if not keyword or keyword in entry["title"].lower() or keyword in entry["body"].lower():
                results.append(entry)
            current = current.next
        return results

    def to_list(self):
        return self.search("")

    def __len__(self):
        return self._size

    def __iter__(self):
        current = self.head
        while current is not None:
            yield current.entry
            current = current.next


def merge_sort(items, key=lambda item: item, reverse=False):
    if len(items) <= 1:
        return list(items)

    mid = len(items) // 2
    left = merge_sort(items[:mid], key, reverse)
    right = merge_sort(items[mid:], key, reverse)
    return _merge(left, right, key, reverse)


def _merge(left, right, key, reverse):
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        left_key, right_key = key(left[i]), key(right[j])
        right_first = right_key > left_key if reverse else right_key < left_key
        if right_first:
            result.append(right[j])
            j += 1
        else:
            result.append(left[i])
            i += 1
    result.extend(left[i:])
    result.extend(right[j:])
    return result


class ResourceNode:
    def __init__(self, node_id, name, description="", url=None):
        self.id = node_id
        self.name = name
        self.description = description
        self.url = url
        self.children = []

    def add_child(self, child):
        self.children.append(child)
        return child

    def is_leaf(self):
        return not self.children

    def count(self):
        return 1 + sum(child.count() for child in self.children)

    def depth_first_search(self, term, path=None):
        path = (path or []) + [self.name]
        term_lower = term.strip().lower()
        results = []
        if term_lower and (term_lower in self.name.lower() or term_lower in self.description.lower()):
            results.append((path, self))
        for child in self.children:
            results.extend(child.depth_first_search(term, path))
        return results

    def breadth_first(self):
        order = []
        queue = Queue([(0, self)])
        while not queue.is_empty():
            level, node = queue.dequeue()
            order.append((level, node))
            for child in node.children:
                queue.enqueue((level + 1, child))
        return order

    def leaves(self):
        if self.is_leaf():
            return [self]
        found = []
        for child in self.children:
            found.extend(child.leaves())
        return found


def build_tree(rows, root_name="Resources"):
    root = ResourceNode(0, root_name)
    nodes = {}
    for row in rows:
        nodes[row["id"]] = ResourceNode(row["id"], row["name"], row["description"], row["url"])
    for row in rows:
        parent = nodes.get(row["parent_id"], root) if row["parent_id"] is not None else root
        parent.add_child(nodes[row["id"]])
    return root


def consecutive_day_streak(days, today=None):
    today = today or date.today()
    day = today if today in days else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count
