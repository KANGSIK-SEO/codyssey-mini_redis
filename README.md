# Mini Redis

`dict` / `set` / `collections` 사용 금지. 핵심 자료구조 직접 구현.

## 직접 구현한 자료구조 (`structures.py`)

- **DoublyLinkedList**: O(1) insert/remove/move-to-front. LRU + 해시맵 체이닝에 재사용.
- **HashMap**: 체이닝 방식, FNV-1a 해시, 로드 팩터 0.75 초과 시 2배 확장.
- **MinHeap**: heapify_up/down 직접 구현, `(expire_at, key)` 튜플 비교.

## 핵심 의미론

- **LRU**: HashMap 엔트리에 LRU DLL 노드 포인터 저장 → O(1) move_to_front.
- **TTL**: MinHeap에 `(expire_at, key)` push, 접근 시 lazy 만료 처리. `expires` HashMap에 cur expire를 따로 둬서 stale 힙 엔트리 무시.
- **메모리 계산**: `used_memory = Σ(len(utf8(key)) + len(utf8(value)))`. 노드/포인터 오버헤드 제외.
- **Eviction**: `used_memory > maxmemory` 동안 LRU tail부터 제거. 단일 엔트리가 maxmemory 초과면 OOM 에러.
- **SET 덮어쓰기**: 기존 TTL 초기화.
- **GET 만료 키**: 먼저 삭제 후 (nil) 반환. LRU 갱신 X.

## 실행

```
python3 main.py
```

## 명령어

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
