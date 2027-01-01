"""밑바닥 자료구조: 이중연결리스트, 해시맵(체이닝), 최소힙.

dict / set / collections 금지. list는 고정길이 배열 수준으로만 사용.
"""


class DLLNode:
    """이중 연결 리스트의 노드. 앞뒤 노드와 데이터를 가진다."""

    __slots__ = ("prev", "next", "data")

    def __init__(self, data):
        """아직 연결되지 않은 노드를 만든다."""
        self.prev = None
        self.next = None
        self.data = data


class DoublyLinkedList:
    """O(1) insert/remove/move-to-front. LRU와 해시맵 체이닝에 모두 재사용."""

    def __init__(self):
        """빈 리스트를 만든다."""
        self.head = None
        self.tail = None
        self.size = 0

    def insert_front(self, data):
        """맨 앞에 데이터를 넣고 새 노드를 반환한다."""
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
        """맨 뒤에 데이터를 넣고 새 노드를 반환한다."""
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
        """맨 앞 노드를 떼어 데이터를 반환한다. 비어 있으면 None."""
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
        """맨 뒤 노드를 떼어 데이터를 반환한다. 비어 있으면 None."""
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
        """이미 리스트에 있는 노드를 O(1)에 떼어낸다."""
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
        """이미 리스트에 있는 노드를 맨 앞으로 옮긴다."""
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
    """버킷에 들어가는 키-값 한 쌍."""

    __slots__ = ("key", "value")

    def __init__(self, key, value):
        """키와 값을 묶는다."""
        self.key = key
        self.value = value


class HashMap:
    """체이닝 방식 해시맵. 로드 팩터 0.75 초과 시 버킷 2배 확장."""

    INITIAL = 16
    LOAD_FACTOR = 0.75

    def __init__(self):
        """빈 버킷 배열을 만든다."""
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
        """키가 들어갈 버킷 번호를 구한다."""
        return self._hash(key) % self.num_buckets

    def _find(self, key):
        """키를 찾아 (버킷, 노드)를 반환한다. 없으면 노드는 None."""
        bucket = self.buckets[self._idx(key)]
        node = bucket.head
        while node:
            if node.data.key == key:
                return bucket, node
            node = node.next
        return bucket, None

    def put(self, key, value):
        """값을 저장한다. 새 키면 True, 덮어썼으면 False를 반환한다."""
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
        """키의 값을 반환한다. 없으면 None."""
        _, node = self._find(key)
        return node.data.value if node else None

    def remove(self, key):
        """키를 지운다. 지웠으면 True, 없었으면 False를 반환한다."""
        bucket, node = self._find(key)
        if not node:
            return False
        bucket.remove_node(node)
        self.size -= 1
        return True

    def contains(self, key):
        """키가 있는지 확인한다."""
        _, node = self._find(key)
        return node is not None

    def keys(self):
        """모든 키를 버킷 순서대로 리스트에 담아 반환한다."""
        out = []
        for bucket in self.buckets:
            node = bucket.head
            while node:
                out.append(node.data.key)
                node = node.next
        return out

    def _resize(self):
        """버킷을 2배로 늘리고 모든 키를 다시 배치한다."""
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
        """빈 힙을 만든다."""
        self.arr = []

    def push(self, item):
        """원소를 넣고 제자리까지 올린다."""
        self.arr.append(item)
        self._heapify_up(len(self.arr) - 1)

    def pop(self):
        """가장 작은 원소를 꺼내 반환한다. 비어 있으면 None."""
        if not self.arr:
            return None
        top = self.arr[0]
        last = self.arr.pop()
        if self.arr:
            self.arr[0] = last
            self._heapify_down(0)
        return top

    def peek(self):
        """가장 작은 원소를 꺼내지 않고 본다. 비어 있으면 None."""
        return self.arr[0] if self.arr else None

    def size(self):
        """원소 개수를 반환한다."""
        return len(self.arr)

    def _heapify_up(self, i):
        """부모보다 작은 동안 부모와 자리를 바꾸며 올라간다."""
        while i > 0:
            parent = (i - 1) // 2
            if self.arr[i] < self.arr[parent]:
                self.arr[i], self.arr[parent] = self.arr[parent], self.arr[i]
                i = parent
            else:
                break

    def _heapify_down(self, i):
        """더 작은 자식과 자리를 바꾸며 내려간다."""
        n = len(self.arr)
        while True:
            left = 2 * i + 1
            right = 2 * i + 2
            smallest = i
            if left < n and self.arr[left] < self.arr[smallest]:
                smallest = left
            if right < n and self.arr[right] < self.arr[smallest]:
                smallest = right
            if smallest == i:
                break
            self.arr[i], self.arr[smallest] = self.arr[smallest], self.arr[i]
            i = smallest
