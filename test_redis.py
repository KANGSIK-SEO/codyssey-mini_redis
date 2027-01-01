"""Mini Redis 단위 테스트. python -m unittest test_redis"""

import time
import unittest

from main import MiniRedis
from structures import DoublyLinkedList, HashMap, MinHeap


class TestDLL(unittest.TestCase):
    def test_insert_and_traverse(self):
        d = DoublyLinkedList()
        d.insert_back("a")
        d.insert_back("b")
        d.insert_back("c")
        self.assertEqual(d.size, 3)
        self.assertEqual(d.head.data, "a")
        self.assertEqual(d.tail.data, "c")

    def test_move_to_front(self):
        d = DoublyLinkedList()
        n1 = d.insert_back("a")
        n2 = d.insert_back("b")
        n3 = d.insert_back("c")
        d.move_to_front(n3)
        self.assertEqual(d.head.data, "c")
        self.assertEqual(d.tail.data, "b")

    def test_remove_node(self):
        d = DoublyLinkedList()
        n = d.insert_back("a")
        d.insert_back("b")
        d.remove_node(n)
        self.assertEqual(d.size, 1)
        self.assertEqual(d.head.data, "b")


class TestHashMap(unittest.TestCase):
    def test_put_get(self):
        m = HashMap()
        m.put("a", 1)
        m.put("b", 2)
        self.assertEqual(m.get("a"), 1)
        self.assertEqual(m.get("b"), 2)
        self.assertIsNone(m.get("z"))

    def test_overwrite(self):
        m = HashMap()
        m.put("a", 1)
        m.put("a", 2)
        self.assertEqual(m.get("a"), 2)
        self.assertEqual(m.size, 1)

    def test_remove(self):
        m = HashMap()
        m.put("a", 1)
        self.assertTrue(m.remove("a"))
        self.assertFalse(m.contains("a"))

    def test_resize_at_load_factor(self):
        m = HashMap()
        initial = m.num_buckets
        for i in range(20):
            m.put(f"key{i}", i)
        self.assertGreater(m.num_buckets, initial)
        # 모든 키가 보존되어야 함
        for i in range(20):
            self.assertEqual(m.get(f"key{i}"), i)


class TestMinHeap(unittest.TestCase):
    def test_push_pop_order(self):
        h = MinHeap()
        for v in [5, 3, 7, 1, 4]:
            h.push(v)
        out = [h.pop() for _ in range(5)]
        self.assertEqual(out, [1, 3, 4, 5, 7])

    def test_tuple_compare(self):
        h = MinHeap()
        h.push((3, "c"))
        h.push((1, "a"))
        h.push((2, "b"))
        self.assertEqual(h.pop()[1], "a")


class TestMiniRedis(unittest.TestCase):
    def setUp(self):
        self.r = MiniRedis()

    def test_set_and_get(self):
        self.assertEqual(self.r.cmd_set("k", "v"), "OK")
        self.assertEqual(self.r.cmd_get("k"), '"v"')

    def test_get_missing(self):
        self.assertEqual(self.r.cmd_get("nope"), "(nil)")

    def test_del(self):
        self.r.cmd_set("k", "v")
        self.assertEqual(self.r.cmd_del("k"), "(integer) 1")
        self.assertEqual(self.r.cmd_del("k"), "(integer) 0")

    def test_exists(self):
        self.r.cmd_set("k", "v")
        self.assertEqual(self.r.cmd_exists("k"), "(integer) 1")
        self.assertEqual(self.r.cmd_exists("z"), "(integer) 0")

    def test_lru_eviction(self):
        self.r.cmd_config_set_maxmemory("20")
        self.r.cmd_set("a", "111")  # 1+3 = 4
        self.r.cmd_set("b", "222")  # 4+4 = 8
        self.r.cmd_set("c", "333")  # 8+4 = 12
        self.r.cmd_set("d", "4444")  # 12+5 = 17
        self.r.cmd_set("e", "55555")  # 17+6 = 23 → eviction
        # a가 가장 오래되어 evict됨
        self.assertEqual(self.r.cmd_get("a"), "(nil)")
        self.assertEqual(self.r.evicted, 1)

    def test_get_updates_lru(self):
        self.r.cmd_config_set_maxmemory("20")
        self.r.cmd_set("a", "111")
        self.r.cmd_set("b", "222")
        self.r.cmd_get("a")  # a 가 다시 최근으로
        self.r.cmd_set("c", "333")
        self.r.cmd_set("d", "4444")
        self.r.cmd_set("e", "55555")
        # b 가 가장 오래되어 evict (a가 아님)
        self.assertEqual(self.r.cmd_get("b"), "(nil)")
        self.assertEqual(self.r.cmd_get("a"), '"111"')

    def test_oom_single_entry(self):
        self.r.cmd_config_set_maxmemory("5")
        result = self.r.cmd_set("toolong", "xyzzy")  # 7+5=12 > 5
        self.assertIn("OOM", result)

    def test_set_resets_ttl(self):
        self.r.cmd_set("k", "v")
        self.r.cmd_expire("k", "100")
        self.r.cmd_set("k", "v2")  # 덮어쓰기
        self.assertEqual(self.r.cmd_ttl("k"), "(integer) -1")

    def test_ttl_no_key(self):
        self.assertEqual(self.r.cmd_ttl("nope"), "(integer) -2")

    def test_ttl_no_expire(self):
        self.r.cmd_set("k", "v")
        self.assertEqual(self.r.cmd_ttl("k"), "(integer) -1")

    def test_expire_then_get_returns_nil_after_lapse(self):
        self.r.cmd_set("k", "v")
        # expire 시각을 과거로 강제 설정 (시간 대기 없이 검증)
        self.r.expires.put("k", time.time() - 1)
        self.assertEqual(self.r.cmd_get("k"), "(nil)")

    def test_dbsize(self):
        self.r.cmd_set("a", "1")
        self.r.cmd_set("b", "2")
        self.assertEqual(self.r.cmd_dbsize(), "(integer) 2")


if __name__ == "__main__":
    unittest.main()
