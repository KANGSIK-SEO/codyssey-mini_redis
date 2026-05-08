"""밑바닥 자료구조: 이중연결리스트, 해시맵(체이닝), 최소힙.

dict / set / collections 금지. list는 고정길이 배열 수준으로만 사용.
"""


class DLLNode:
    __slots__ = ("prev", "next", "data")

    def __init__(self, data):
        self.prev = None
        self.next = None
        self.data = data


class DoublyLinkedList:
    """O(1) insert/remove/move-to-front. LRU와 해시맵 체이닝에 모두 재사용."""

    def __init__(self):
        self.head = None
        self.tail = None
        self.size = 0

    def insert_front(self, data):
        node = DLLNode(data)
        if self.head is None:
            self.head = self.tail = node
        else:
            node.next = self.head
            self.head.prev = node
            self.head = node
        self.size += 1
        return node

    def insert_back(self, data):
        node = DLLNode(data)
        if self.tail is None:
            self.head = self.tail = node
        else:
            node.prev = self.tail
            self.tail.next = node
            self.tail = node
        self.size += 1
        return node

    def remove_front(self):
        if self.head is None:
            return None
        node = self.head
        self.head = node.next
        if self.head:
            self.head.prev = None
        else:
            self.tail = None
        self.size -= 1
        return node.data

    def remove_back(self):
        if self.tail is None:
            return None
        node = self.tail
        self.tail = node.prev
        if self.tail:
            self.tail.next = None
        else:
            self.head = None
        self.size -= 1
        return node.data

    def remove_node(self, node):
        if node.prev:
            node.prev.next = node.next
        else:
            self.head = node.next
        if node.next:
            node.next.prev = node.prev
        else:
            self.tail = node.prev
        self.size -= 1

    def move_to_front(self, node):
        if node is self.head:
            return
        # detach
        if node.prev:
            node.prev.next = node.next
        if node.next:
            node.next.prev = node.prev
        if node is self.tail:
            self.tail = node.prev
        # attach to head
        node.prev = None
        node.next = self.head
        if self.head:
            self.head.prev = node
        self.head = node
        if self.tail is None:
            self.tail = node


class HashMapEntry:
    __slots__ = ("key", "value")

    def __init__(self, key, value):
        self.key = key
        self.value = value


class HashMap:
    """체이닝 방식 해시맵. 로드 팩터 0.75 초과 시 버킷 2배 확장."""

    INITIAL = 16
    LOAD_FACTOR = 0.75

    def __init__(self):
        self.num_buckets = self.INITIAL
        self.buckets = [DoublyLinkedList() for _ in range(self.num_buckets)]
        self.size = 0

    def _hash(self, key):
        # FNV-1a 32bit (직접 구현)
        h = 2166136261
        for b in key.encode("utf-8"):
            h ^= b
            h = (h * 16777619) & 0xFFFFFFFF
        return h

    def _idx(self, key):
        return self._hash(key) % self.num_buckets

    def _find(self, key):
        bucket = self.buckets[self._idx(key)]
        node = bucket.head
        while node:
            if node.data.key == key:
                return bucket, node
            node = node.next
        return bucket, None

    def put(self, key, value):
        bucket, node = self._find(key)
        if node:
            node.data.value = value
            return False
        bucket.insert_back(HashMapEntry(key, value))
        self.size += 1
        if self.size > self.LOAD_FACTOR * self.num_buckets:
            self._resize()
        return True

    def get(self, key):
        _, node = self._find(key)
        return node.data.value if node else None

    def remove(self, key):
        bucket, node = self._find(key)
        if not node:
            return False
        bucket.remove_node(node)
        self.size -= 1
        return True

    def contains(self, key):
        _, node = self._find(key)
        return node is not None

    def keys(self):
        out = []
        for bucket in self.buckets:
            node = bucket.head
            while node:
                out.append(node.data.key)
                node = node.next
        return out

    def _resize(self):
        old = self.buckets
        self.num_buckets *= 2
        self.buckets = [DoublyLinkedList() for _ in range(self.num_buckets)]
        self.size = 0
        for bucket in old:
            node = bucket.head
            while node:
                self.put(node.data.key, node.data.value)
                node = node.next


class MinHeap:
    """튜플 비교 기반 최소힙. (expire_at, key) 형태로 사용."""

    def __init__(self):
        self.arr = []

    def push(self, item):
        self.arr.append(item)
        self._heapify_up(len(self.arr) - 1)

    def pop(self):
        if not self.arr:
            return None
        top = self.arr[0]
        last = self.arr.pop()
        if self.arr:
            self.arr[0] = last
            self._heapify_down(0)
        return top

    def peek(self):
        return self.arr[0] if self.arr else None

    def size(self):
        return len(self.arr)

    def _heapify_up(self, i):
        while i > 0:
            parent = (i - 1) // 2
            if self.arr[i] < self.arr[parent]:
                self.arr[i], self.arr[parent] = self.arr[parent], self.arr[i]
                i = parent
            else:
                break

    def _heapify_down(self, i):
        n = len(self.arr)
        while True:
            l = 2 * i + 1
            r = 2 * i + 2
            smallest = i
            if l < n and self.arr[l] < self.arr[smallest]:
                smallest = l
            if r < n and self.arr[r] < self.arr[smallest]:
                smallest = r
            if smallest == i:
                break
            self.arr[i], self.arr[smallest] = self.arr[smallest], self.arr[i]
            i = smallest
