"""Mini Redis CLI — String 명령어 + 메모리 관리(LRU) + TTL(힙 기반)."""

import shlex
import time

from structures import DoublyLinkedList, HashMap, MinHeap


class MiniRedis:
    """메모리 제한과 만료 시간을 지원하는 키-값 저장소."""

    def __init__(self):
        """빈 저장소를 만든다. 메모리 제한은 없다."""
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
        """현재 시각(초)을 반환한다."""
        return time.time()

    def _value_size(self, key, value):
        """키와 값의 UTF-8 바이트 수를 더한다."""
        return len(key.encode("utf-8")) + len(value.encode("utf-8"))

    def _used_memory(self):
        """저장된 모든 키와 값의 바이트 수를 더한다."""
        total = 0
        # store는 dict가 아니라 직접 만든 HashMap이라 keys()가 필요하다
        for k in self.store.keys():  # noqa: SIM118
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
        """메모리 제한 이하가 될 때까지 오래 안 쓴 키부터 지운다."""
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
        """SET: 값을 저장한다. 제한을 넘으면 오래 안 쓴 키를 지운다."""
        # 단일 엔트리가 max_memory 초과면 OOM
        if (
            self.max_memory > 0
            and self._value_size(key, value) > self.max_memory
        ):
            return (
                "(error) OOM command not allowed "
                "when used_memory > 'maxmemory'"
            )
        # 기존 엔트리 덮어쓰기 → TTL 초기화
        if self.store.contains(key):
            self._delete_internal(key)
        node = self.lru.insert_front(key)
        self.store.put(key, (value, node, None))
        self._evict_until_under_limit()
        return "OK"

    def cmd_get(self, key):
        """GET: 값을 조회하고 최근 사용으로 표시한다. 없으면 (nil)."""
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
        """DEL: 키를 지운다. 지웠으면 1, 없으면 0."""
        self._drain_expired_heap()
        # 만료된 키도 삭제 시도 시 0
        if self._expire_if_needed(key):
            return "(integer) 0"
        if self._delete_internal(key):
            return "(integer) 1"
        return "(integer) 0"

    def cmd_exists(self, key):
        """EXISTS: 키가 있으면 1, 없으면 0."""
        self._drain_expired_heap()
        if self._expire_if_needed(key):
            return "(integer) 0"
        return "(integer) 1" if self.store.contains(key) else "(integer) 0"

    def cmd_dbsize(self):
        """DBSIZE: 키 개수를 반환한다."""
        self._drain_expired_heap()
        return f"(integer) {self.store.size}"

    def cmd_keys(self):
        """KEYS: 모든 키를 번호와 함께 나열한다."""
        self._drain_expired_heap()
        ks = self.store.keys()
        if not ks:
            return "(empty array)"
        return "\n".join([f'{i + 1}) "{k}"' for i, k in enumerate(ks)])

    def cmd_config_set_maxmemory(self, bytes_str):
        """CONFIG SET maxmemory: 메모리 제한(바이트)을 바꾼다. 0은 무제한."""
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
        """INFO memory: 사용량, 제한, 제거된 키 개수를 보여준다."""
        used = self._used_memory()
        return (
            f"used_memory:{used}\n"
            f"maxmemory:{self.max_memory}\n"
            f"evicted_keys:{self.evicted}"
        )

    def cmd_expire(self, key, seconds_str):
        """EXPIRE: 만료까지 남은 초를 정한다. 0 이하면 바로 지운다."""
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
        # 기존 expire가 있으면 덮어씀 (heap에는 stale 엔트리로 남으나
        # _drain_expired_heap에서 cur_exp 확인)
        self.expires.put(key, exp_at)
        self.ttl_heap.push((exp_at, key))
        return "(integer) 1"

    def cmd_ttl(self, key):
        """TTL: 남은 초를 반환한다. 키가 없으면 -2, 만료가 없으면 -1."""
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
    """입력 한 줄을 명령어로 나눠 실행하고 결과 글을 반환한다."""
    try:
        toks = shlex.split(line)
    except ValueError as e:
        return f"(error) Parse error: {e}"
    if not toks:
        return None
    head = toks[0].upper()
    args = toks[1:]

    # 표에서 (명령어 이름, 인자 개수, 실행 함수)를 찾는다
    for name, arg_count, handler in _fixed_arity_commands(redis):
        if head == name:
            if len(args) != arg_count:
                return (
                    "(error) ERR wrong number of arguments "
                    f"for '{head}' command"
                )
            return handler(*args)
    return _run_special_command(redis, toks[0], args)


def _fixed_arity_commands(redis):
    """인자 개수를 검사하는 명령어 표. dict 금지 과제라 튜플로 만든다."""
    return (
        ("SET", 2, redis.cmd_set),
        ("GET", 1, redis.cmd_get),
        ("DEL", 1, redis.cmd_del),
        ("EXISTS", 1, redis.cmd_exists),
        ("EXPIRE", 2, redis.cmd_expire),
        ("TTL", 1, redis.cmd_ttl),
    )


def _run_special_command(redis, name, args):
    """인자 모양이 특별하거나 인자를 보지 않는 명령어를 실행한다."""
    head = name.upper()
    if head == "DBSIZE":
        return redis.cmd_dbsize()
    if head == "KEYS":
        return redis.cmd_keys()
    if head == "CONFIG":
        if (
            len(args) == 3
            and args[0].upper() == "SET"
            and args[1].lower() == "maxmemory"
        ):
            return redis.cmd_config_set_maxmemory(args[2])
        return "(error) ERR unsupported CONFIG syntax"
    if head == "INFO":
        if len(args) == 1 and args[0].lower() == "memory":
            return redis.cmd_info_memory()
        return "(error) ERR unsupported INFO section"
    if head == "HELP":
        return USAGE
    return f"(error) ERR unknown command '{name}'"


def main():
    """명령을 입력받아 실행하고 결과를 출력하기를 반복한다."""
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
