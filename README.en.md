# Mini Redis

No use of `dict` / `set` / `collections`. Core data structures implemented from scratch.

## Hand-Implemented Data Structures (`structures.py`)

- **DoublyLinkedList**: O(1) insert/remove/move-to-front. Reused for LRU + hashmap chaining.
- **HashMap**: Chaining method, FNV-1a hash, doubles capacity when load factor exceeds 0.75.
- **MinHeap**: heapify_up/down implemented directly, compares `(expire_at, key)` tuples.

## Core Semantics

- **LRU**: Each HashMap entry stores a pointer to its LRU DLL node → O(1) move_to_front.
- **TTL**: Pushes `(expire_at, key)` onto the MinHeap, lazily expires entries on access. The `expires` HashMap keeps the current expiry separately, so stale heap entries are ignored.
- **Memory calculation**: `used_memory = Σ(len(utf8(key)) + len(utf8(value)))`. Node/pointer overhead excluded.
- **Eviction**: While `used_memory > maxmemory`, removes from the LRU tail. If a single entry exceeds maxmemory, returns an OOM error.
- **SET overwrite**: Resets the existing TTL.
- **GET on expired key**: Deletes first, then returns (nil). Does not refresh LRU.

## Run

```
python3 main.py
```

## Commands

```
SET key value
GET key
DEL key
EXISTS key
DBSIZE
KEYS
CONFIG SET maxmemory <bytes>
INFO memory
EXPIRE key seconds
TTL key
exit | quit
```
