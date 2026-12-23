"""
structures.py - Hand-written data structures and algorithms
============================================================

Each class/function here is used by a real feature (not added just for marks):

    Structure / algorithm   Used by                       Purpose
    ---------------------   ---------------------------   ------------------------------
    Stack (LIFO)            mood_service.MoodService      "Undo last check-in"
    Queue (FIFO)            goal_service, emergency       "Up next" tasks, help requests
    JournalLinkedList       journal page + service        in-memory list of notes, search
    merge_sort              news_service                  sort articles by date / title
    ResourceNode (tree)     resource_service              categories -> topics -> links
    consecutive_day_streak  mood + goals                  "Day N" streak counters

Complexity summary (n = number of items)
    Stack.push / pop / peek     O(1)
    Queue.enqueue / dequeue     O(1)   (linked nodes with front AND rear pointers)
    LinkedList insert_sorted    O(n)   (walk to the right place)
    LinkedList find / delete    O(n)   (walk until found)
    LinkedList search(keyword)  O(n * m) where m = average text length
    merge_sort                  O(n log n) time, O(n) extra space, STABLE
    tree DFS search / count     O(V)   (every node visited once; for a tree E = V - 1,
                                        so this equals the O(V + E) graph bound)
    consecutive_day_streak      O(k)   where k = streak length
"""

from datetime import date, timedelta


# ===========================================================================
# STACK - Last In, First Out
# ===========================================================================
class Stack:
    """
    A stack: the LAST item pushed is the FIRST item popped (like a pile of plates).

    Implementation: a Python list where the END of the list is the TOP of the
    stack. Appending to / popping from the end of a list is O(1).

    max_size (optional) makes it a bounded stack: when full, the OLDEST item
    (bottom) is dropped so the undo history cannot grow forever.

    Pseudocode
        PUSH(item):  IF full THEN remove bottom item;  add item to top
        POP():       IF empty THEN error;  remove and RETURN top item
        PEEK():      IF empty THEN error;  RETURN top item without removing it
    """

    def __init__(self, max_size=None):
        self._items = []
        self.max_size = max_size

    def push(self, item):
        if self.max_size is not None and len(self._items) >= self.max_size:
            self._items.pop(0)          # drop the oldest (bottom) item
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


# ===========================================================================
# QUEUE - First In, First Out
# ===========================================================================
class _QueueNode:
    """One box in the queue: holds a value and a pointer to the box behind it."""
    __slots__ = ("value", "next")

    def __init__(self, value):
        self.value = value
        self.next = None


class Queue:
    """
    A queue: the FIRST item added is the FIRST item removed (like a line at a till).

    Implementation: a singly linked list with TWO pointers:
        front -> the node that will leave next
        rear  -> the node that joined last
    Keeping both pointers makes enqueue AND dequeue O(1). (Using list.pop(0)
    would be O(n) because every other item would have to shift left.)

    Pseudocode
        ENQUEUE(x):
            node <- new node(x)
            IF queue empty THEN front <- node, rear <- node
            ELSE rear.next <- node, rear <- node
        DEQUEUE():
            IF queue empty THEN error
            value <- front.value
            front <- front.next
            IF front is null THEN rear <- null      (queue became empty)
            RETURN value
    """

    def __init__(self, items=None):
        self.front = None
        self.rear = None
        self._size = 0
        for item in items or []:
            self.enqueue(item)

    def enqueue(self, value):
        node = _QueueNode(value)
        if self.rear is None:                 # empty queue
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
        if self.front is None:                # queue is now empty
            self.rear = None
        self._size -= 1
        return value

    def peek(self):
        if self.front is None:
            raise IndexError("peek at an empty queue")
        return self.front.value

    def remove(self, value):
        """
        Remove the first node holding `value` (used when a queued task is
        deleted or completed early). O(n). Returns True if something was removed.
        """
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
        """Walk from front to rear without removing anything."""
        current = self.front
        while current is not None:
            yield current.value
            current = current.next

    def __contains__(self, value):
        return any(item == value for item in self)


# ===========================================================================
# LINKED LIST - journal entries
# ===========================================================================
class JournalNode:
    """
    One node of the journal linked list.
      entry -> dict with id, title, body, updated_at, bookmarked
      next  -> pointer to the next node (None at the end of the list)
    """
    __slots__ = ("entry", "next")

    def __init__(self, entry, next_node=None):
        self.entry = entry
        self.next = next_node


class JournalLinkedList:
    """
    A singly linked list of journal entries kept in NEWEST-FIRST order
    (by updated_at), which is the order shown under "My Notes".

    SQLite is still the permanent store. This list is the in-memory working
    copy the Journaling page uses, so adding, editing, deleting and searching
    happen by walking nodes rather than re-querying the database every time.

    Operations
        insert_sorted(entry)  walk until the next node is older, link in there   O(n)
        delete(entry_id)      walk with 'previous' pointer, re-link around it    O(n)
        find(entry_id)        walk until ids match                                O(n)
        search(keyword)       walk every node, collect matches                    O(n*m)
    """

    def __init__(self):
        self.head = None
        self._size = 0

    @staticmethod
    def _is_newer(a, b):
        """True if entry a should appear BEFORE entry b (newer first; ties: higher id first)."""
        return (a["updated_at"], a["id"]) > (b["updated_at"], b["id"])

    def insert_sorted(self, entry):
        """
        Insert keeping newest-first order.

        Pseudocode
            node <- new node(entry)
            IF head is null OR entry is newer than head:
                node.next <- head ; head <- node
            ELSE:
                current <- head
                WHILE current.next is not null AND current.next is newer than entry:
                    current <- current.next
                node.next <- current.next ; current.next <- node
        """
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
        """
        Remove the node whose entry has this id. Returns the removed entry or None.

        Pseudocode
            previous <- null ; current <- head
            WHILE current is not null:
                IF current.entry.id = entry_id:
                    IF previous is null THEN head <- current.next
                    ELSE previous.next <- current.next
                    RETURN current.entry
                previous <- current ; current <- current.next
            RETURN null
        """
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
        """Linear search by id. Returns the entry dict or None."""
        current = self.head
        while current is not None:
            if current.entry["id"] == entry_id:
                return current.entry
            current = current.next
        return None

    def replace(self, entry):
        """Edit = delete the old node then insert the updated one (it moves to the top)."""
        self.delete(entry["id"])
        self.insert_sorted(entry)

    def search(self, keyword):
        """
        Traverse every node and return entries whose title or body contains the
        keyword (case-insensitive). An empty keyword returns everything.
        """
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


# ===========================================================================
# MERGE SORT - divide and conquer, O(n log n), stable
# ===========================================================================
def merge_sort(items, key=lambda item: item, reverse=False):
    """
    Return a NEW sorted list (the input list is not changed).

    How it works (divide and conquer):
      1. DIVIDE:  a list of 0 or 1 items is already sorted (base case).
                  Otherwise split it into a left half and a right half.
      2. CONQUER: sort each half by calling merge_sort recursively.
      3. COMBINE: merge the two sorted halves into one sorted list.

    Why O(n log n)?  The list is halved log2(n) times, and at each level of
    halving the merge step touches all n items once.

    STABLE: when two items have equal keys, the one from the LEFT half is taken
    first, so items with the same date keep their original relative order.

    key     : function that extracts what to compare (e.g. lambda a: a["published_on"])
    reverse : True for descending (newest first / Z-A)

    Pseudocode
        MERGE_SORT(list):
            IF length(list) <= 1 THEN RETURN list
            mid <- length(list) DIV 2
            left  <- MERGE_SORT(list[0 .. mid-1])
            right <- MERGE_SORT(list[mid .. end])
            RETURN MERGE(left, right)

        MERGE(left, right):
            result <- empty ; i <- 0 ; j <- 0
            WHILE i < length(left) AND j < length(right):
                IF right[j] must come BEFORE left[i] THEN append right[j], j <- j+1
                ELSE append left[i], i <- i+1          (ties take LEFT = stable)
            append the remaining items of left and right
            RETURN result
    """
    if len(items) <= 1:
        return list(items)

    mid = len(items) // 2
    left = merge_sort(items[:mid], key, reverse)
    right = merge_sort(items[mid:], key, reverse)
    return _merge(left, right, key, reverse)


def _merge(left, right, key, reverse):
    """Merge two already-sorted lists into one sorted list."""
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        left_key, right_key = key(left[i]), key(right[j])
        # "right must come first" - strict comparison so ties keep left first.
        right_first = right_key > left_key if reverse else right_key < left_key
        if right_first:
            result.append(right[j])
            j += 1
        else:
            result.append(left[i])
            i += 1
    result.extend(left[i:])           # at most one of these two has items left
    result.extend(right[j:])
    return result


# ===========================================================================
# TREE - resource categories
# ===========================================================================
class ResourceNode:
    """
    One node in the resources tree.
        name, description
        url       -> only LEAF nodes (actual links) have a url
        children  -> list of child ResourceNode objects

    Example shape:
        Resources (root)
        ├── Did you know!
        │   ├── Myth busters  (url)
        │   └── Panic attack hacks (url)
        └── Videos
            └── Guided meditation (url)
    """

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

    # ---- recursive algorithms -------------------------------------------
    def count(self):
        """
        Number of nodes in this subtree (recursion).
        Base case: a leaf counts as 1. Recursive case: 1 + count of each child.
        """
        return 1 + sum(child.count() for child in self.children)

    def depth_first_search(self, term, path=None):
        """
        Recursive DFS (pre-order: visit node, then children left to right).
        Returns a list of (path, node) for every node whose name or description
        contains `term`. `path` is the list of names from the root, so the GUI
        can show "Did you know! > Grounding techniques".

        Pseudocode
            DFS(node, term, path):
                results <- empty
                IF node matches term THEN add (path + node.name, node) to results
                FOR each child of node:
                    results <- results + DFS(child, term, path + node.name)
                RETURN results
        """
        path = (path or []) + [self.name]
        term_lower = term.strip().lower()
        results = []
        if term_lower and (term_lower in self.name.lower() or term_lower in self.description.lower()):
            results.append((path, self))
        for child in self.children:
            results.extend(child.depth_first_search(term, path))
        return results

    def breadth_first(self):
        """
        Iterative BFS using our Queue: visit level by level.
        Returns a list of (level, node). Used for a level-ordered listing/tests.
        """
        order = []
        queue = Queue([(0, self)])
        while not queue.is_empty():
            level, node = queue.dequeue()
            order.append((level, node))
            for child in node.children:
                queue.enqueue((level + 1, child))
        return order

    def leaves(self):
        """All link nodes in this subtree (recursive)."""
        if self.is_leaf():
            return [self]
        found = []
        for child in self.children:
            found.extend(child.leaves())
        return found


def build_tree(rows, root_name="Resources"):
    """
    Turn flat database rows (id, parent_id, name, description, url, position)
    into a tree. Two passes, O(n):
      pass 1: make a node for every row and store it in a dictionary by id
      pass 2: attach every node to its parent (or to the root if parent_id is None)
    Rows should be given in 'position' order so children appear in that order.
    """
    root = ResourceNode(0, root_name)
    nodes = {}
    for row in rows:
        nodes[row["id"]] = ResourceNode(row["id"], row["name"], row["description"], row["url"])
    for row in rows:
        parent = nodes.get(row["parent_id"], root) if row["parent_id"] is not None else root
        parent.add_child(nodes[row["id"]])
    return root


# ===========================================================================
# STREAK - consecutive days
# ===========================================================================
def consecutive_day_streak(days, today=None):
    """
    Count how many days in a row (ending today, or yesterday) appear in `days`.

    days  : a set of date objects on which the user did something
    today : injectable for testing

    The streak is not broken just because today's check-in hasn't happened
    yet: if today is missing we start counting from yesterday.

    Pseudocode
        d <- today
        IF d NOT IN days THEN d <- d - 1 day
        count <- 0
        WHILE d IN days:
            count <- count + 1
            d <- d - 1 day
        RETURN count
    """
    today = today or date.today()
    day = today if today in days else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count
