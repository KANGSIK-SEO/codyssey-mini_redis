"""Mini Redis CLI — String 명령어 + 메모리 관리(LRU) + TTL(힙 기반)."""

import shlex
import time

from structures import DoublyLinkedList, HashMap, MinHeap


class MiniRedis:
    def __init__(self):
        # 데이터 저장: key -> (value, lru_node, expire_at_or_None)
        self.store = HashMap()
        # LRU: 가장 최근 사용 = head, 가장 오래됨 = tail
        # 각 노드 data = key (string)
        self.lru = DoublyLinkedList()
        # TTL 힙: (expire_at, key)
        self.ttl_heap = MinHeap()
        # TTL 만료시각: key -> expire_at (lazy invalidation에 활용)
        self.expires = HashMap()
        # 메모리 제한 (0 = 무제한)
        self.max_memory = 0
        self.evicted = 0

    # ---- 헬퍼 ----
    def _now(self):
        return time.time()

    def _value_size(self, key, value):
        return len(key.encode("utf-8")) + len(value.encode("utf-8"))

    def _used_memory(self):
        total = 0
        for k in self.store.keys():
            entry = self.store.get(k)
            if entry is None:
                continue
            value, _, _ = entry
            total += self._value_size(k, value)
        return total

    def _delete_internal(self, key):
        """내부 삭제: 데이터/LRU/TTL 모두 정리."""
        entry = self.store.get(key)
        if entry is None:
            return False
        _, lru_node, _ = entry
        self.lru.remove_node(lru_node)
        self.store.remove(key)
        if self.expires.contains(key):
            self.expires.remove(key)
        return True

    def _expire_if_needed(self, key):
        """접근 직전에 만료 키를 lazy 삭제. 만료됐으면 True 반환."""
        exp = self.expires.get(key)
        if exp is None:
            return False
        if self._now() >= exp:
            self._delete_internal(key)
            return True
        return False

    def _drain_expired_heap(self):
        """힙 top이 만료된 키면 처리. lazy 정리 보조."""
        now = self._now()
        while self.ttl_heap.size() > 0:
            exp, key = self.ttl_heap.peek()
            if exp > now:
                break
            self.ttl_heap.pop()
            cur_exp = self.expires.get(key)
            # cur_exp이 다르면 stale 엔트리 (재설정됨)
            if cur_exp == exp:
                self._delete_internal(key)

    def _evict_until_under_limit(self):
        if self.max_memory <= 0:
            return
        while self._used_memory() > self.max_memory:
            if self.lru.size == 0:
                return
            old_key = self.lru.tail.data
            self._delete_internal(old_key)
            self.evicted += 1

    # ---- 명령어 ----
    def cmd_set(self, key, value):
        # 단일 엔트리가 max_memory 초과면 OOM
        if (
            self.max_memory > 0
            and self._value_size(key, value) > self.max_memory
        ):
            return "(error) OOM command not allowed when used_memory > 'maxmemory'"
        # 기존 엔트리 덮어쓰기 → TTL 초기화
        if self.store.contains(key):
            self._delete_internal(key)
        node = self.lru.insert_front(key)
        self.store.put(key, (value, node, None))
        self._evict_until_under_limit()
        return "OK"

    def cmd_get(self, key):
        self._drain_expired_heap()
        if self._expire_if_needed(key):
            return "(nil)"
        entry = self.store.get(key)
        if entry is None:
            return "(nil)"
        value, lru_node, _ = entry
        # LRU 갱신
        self.lru.move_to_front(lru_node)
        return f'"{value}"'

    def cmd_del(self, key):
        self._drain_expired_heap()
        # 만료된 키도 삭제 시도 시 0
        if self._expire_if_needed(key):
            return "(integer) 0"
        if self._delete_internal(key):
            return "(integer) 1"
        return "(integer) 0"

    def cmd_exists(self, key):
        self._drain_expired_heap()
        if self._expire_if_needed(key):
            return "(integer) 0"
        return "(integer) 1" if self.store.contains(key) else "(integer) 0"

    def cmd_dbsize(self):
        self._drain_expired_heap()
        return f"(integer) {self.store.size}"

    def cmd_keys(self):
        self._drain_expired_heap()
        ks = self.store.keys()
        if not ks:
            return "(empty array)"
        return "\n".join([f'{i + 1}) "{k}"' for i, k in enumerate(ks)])

    def cmd_config_set_maxmemory(self, bytes_str):
        try:
            n = int(bytes_str)
            if n < 0:
                raise ValueError
        except ValueError:
            return "(error) ERR value is not an integer or out of range"
        self.max_memory = n
        if n > 0:
            self._evict_until_under_limit()
        return "OK"

    def cmd_info_memory(self):
        used = self._used_memory()
        return (
            f"used_memory:{used}\n"
            f"maxmemory:{self.max_memory}\n"
            f"evicted_keys:{self.evicted}"
        )

    def cmd_expire(self, key, seconds_str):
        try:
            secs = int(seconds_str)
        except ValueError:
            return "(error) ERR value is not an integer or out of range"
        self._drain_expired_heap()
        if self._expire_if_needed(key) or not self.store.contains(key):
            return "(integer) 0"
        if secs <= 0:
            self._delete_internal(key)
            return "(integer) 1"
        exp_at = self._now() + secs
        # 기존 expire가 있으면 덮어씀 (heap에는 stale 엔트리로 남으나 _drain_expired_heap에서 cur_exp 확인)
        self.expires.put(key, exp_at)
        self.ttl_heap.push((exp_at, key))
        return "(integer) 1"

    def cmd_ttl(self, key):
        self._drain_expired_heap()
        if self._expire_if_needed(key):
            return "(integer) -2"
        if not self.store.contains(key):
            return "(integer) -2"
        exp = self.expires.get(key)
        if exp is None:
            return "(integer) -1"
        remaining = int(exp - self._now())
        return f"(integer) {max(0, remaining)}"


USAGE = """\
Commands:
  SET key value         값 저장 (LRU 갱신, TTL 초기화)
  GET key               값 조회 (LRU 갱신)
  DEL key               삭제
  EXISTS key            존재 확인
  DBSIZE                키 개수
  KEYS                  전체 키 목록
  CONFIG SET maxmemory N    메모리 제한 (바이트, 0=무제한)
  INFO memory           메모리 통계
  EXPIRE key seconds    만료 시각 설정
  TTL key               남은 만료 시간
  exit | quit
"""


def dispatch(redis, line):
    try:
        toks = shlex.split(line)
    except ValueError as e:
        return f"(error) Parse error: {e}"
    if not toks:
        return None
    head = toks[0].upper()

    if head == "SET":
        if len(toks) != 3:
            return "(error) ERR wrong number of arguments for 'SET' command"
        return redis.cmd_set(toks[1], toks[2])
    if head == "GET":
        if len(toks) != 2:
            return "(error) ERR wrong number of arguments for 'GET' command"
        return redis.cmd_get(toks[1])
    if head == "DEL":
        if len(toks) != 2:
            return "(error) ERR wrong number of arguments for 'DEL' command"
        return redis.cmd_del(toks[1])
    if head == "EXISTS":
        if len(toks) != 2:
            return "(error) ERR wrong number of arguments for 'EXISTS' command"
        return redis.cmd_exists(toks[1])
    if head == "DBSIZE":
        return redis.cmd_dbsize()
    if head == "KEYS":
        return redis.cmd_keys()
    if head == "CONFIG":
        if (
            len(toks) == 4
            and toks[1].upper() == "SET"
            and toks[2].lower() == "maxmemory"
        ):
            return redis.cmd_config_set_maxmemory(toks[3])
        return "(error) ERR unsupported CONFIG syntax"
    if head == "INFO":
        if len(toks) == 2 and toks[1].lower() == "memory":
            return redis.cmd_info_memory()
        return "(error) ERR unsupported INFO section"
    if head == "EXPIRE":
        if len(toks) != 3:
            return "(error) ERR wrong number of arguments for 'EXPIRE' command"
        return redis.cmd_expire(toks[1], toks[2])
    if head == "TTL":
        if len(toks) != 2:
            return "(error) ERR wrong number of arguments for 'TTL' command"
        return redis.cmd_ttl(toks[1])
    if head == "HELP":
        return USAGE
    return f"(error) ERR unknown command '{toks[0]}'"


def main():
    redis = MiniRedis()
    print("mini-redis v0.1 (HELP for commands)")
    while True:
        try:
            line = input("mini-redis> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line.lower() in ("exit", "quit"):
            break
        out = dispatch(redis, line)
        if out is not None:
            print(out)


if __name__ == "__main__":
    main()
