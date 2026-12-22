"""Problem-disjoint Python clone dataset for training and held-out evaluation.

Every problem family appears in exactly ONE split (train, valid, or test), so
validation and test evaluate generalization to unseen Python algorithms and
hard negative pairs (similar syntax, different semantics).
"""
from __future__ import annotations

import itertools
import random


# Each entry is (problem_id, [distinct_implementations...])
# Train, valid, and test use strictly disjoint problem families.
TRAIN_FAMILIES: list[tuple[str, list[str]]] = [
    ("sum_list", [
        "def sum_nums(nums):\n    total = 0\n    for n in nums:\n        total += n\n    return total\n",
        "def add_all(values):\n    return sum(values)\n",
        "def accumulate(items):\n    idx = 0\n    acc = 0\n    while idx < len(items):\n        acc = acc + items[idx]\n        idx += 1\n    return acc\n",
        "def sum_recursive(arr):\n    if not arr:\n        return 0\n    return arr[0] + sum_recursive(arr[1:])\n",
    ]),
    ("product_list", [
        "def prod_nums(nums):\n    result = 1\n    for n in nums:\n        result *= n\n    return result\n",
        "def multiply_all(values):\n    idx = 0\n    out = 1\n    while idx < len(values):\n        out = out * values[idx]\n        idx += 1\n    return out\n",
        "def prod_recursive(arr):\n    if not arr:\n        return 1\n    return arr[0] * prod_recursive(arr[1:])\n",
        "def compute_product(items):\n    ans = 1\n    for x in items:\n        ans = ans * x\n    return ans\n",
    ]),
    ("max_element", [
        "def max_val(nums):\n    best = nums[0]\n    for n in nums[1:]:\n        if n > best:\n            best = n\n    return best\n",
        "def highest(values):\n    return max(values)\n",
        "def find_biggest(arr):\n    top = arr[0]\n    i = 1\n    while i < len(arr):\n        if arr[i] > top:\n            top = arr[i]\n        i += 1\n    return top\n",
        "def largest_sorted(items):\n    return sorted(items)[-1]\n",
    ]),
    ("min_element", [
        "def min_val(nums):\n    low = nums[0]\n    for n in nums[1:]:\n        if n < low:\n            low = n\n    return low\n",
        "def lowest(values):\n    return min(values)\n",
        "def find_smallest(arr):\n    small = arr[0]\n    i = 1\n    while i < len(arr):\n        if arr[i] < small:\n            small = arr[i]\n        i += 1\n    return small\n",
        "def smallest_sorted(items):\n    return sorted(items)[0]\n",
    ]),
    ("filter_even", [
        "def get_evens(nums):\n    out = []\n    for n in nums:\n        if n % 2 == 0:\n            out.append(n)\n    return out\n",
        "def even_comp(values):\n    return [v for v in values if v % 2 == 0]\n",
        "def keep_even(arr):\n    res = []\n    i = 0\n    while i < len(arr):\n        if arr[i] % 2 == 0:\n            res.append(arr[i])\n        i += 1\n    return res\n",
        "def select_even(items):\n    return list(filter(lambda x: x % 2 == 0, items))\n",
    ]),
    ("filter_odd", [
        "def get_odds(nums):\n    out = []\n    for n in nums:\n        if n % 2 != 0:\n            out.append(n)\n    return out\n",
        "def odd_comp(values):\n    return [v for v in values if v % 2 == 1]\n",
        "def keep_odd(arr):\n    res = []\n    i = 0\n    while i < len(arr):\n        if arr[i] % 2 != 0:\n            res.append(arr[i])\n        i += 1\n    return res\n",
        "def select_odd(items):\n    return list(filter(lambda x: x % 2 != 0, items))\n",
    ]),
    ("factorial", [
        "def fact_iter(n):\n    res = 1\n    for k in range(2, n + 1):\n        res *= k\n    return res\n",
        "def fact_rec(n):\n    if n <= 1:\n        return 1\n    return n * fact_rec(n - 1)\n",
        "def fact_while(num):\n    ans = 1\n    cur = num\n    while cur > 1:\n        ans *= cur\n        cur -= 1\n    return ans\n",
        "def compute_factorial(m):\n    out = 1\n    for i in range(1, m + 1):\n        out = out * i\n    return out\n",
    ]),
    ("fibonacci", [
        "def fib_iter(n):\n    if n < 2:\n        return n\n    a, b = 0, 1\n    for _ in range(2, n + 1):\n        a, b = b, a + b\n    return b\n",
        "def fib_rec(n):\n    if n < 2:\n        return n\n    return fib_rec(n - 1) + fib_rec(n - 2)\n",
        "def fib_while(num):\n    if num <= 1:\n        return num\n    prev, curr = 0, 1\n    step = 2\n    while step <= num:\n        nxt = prev + curr\n        prev = curr\n        curr = nxt\n        step += 1\n    return curr\n",
        "def fib_dp(k):\n    if k < 2:\n        return k\n    seq = [0, 1]\n    for _ in range(2, k + 1):\n        seq.append(seq[-1] + seq[-2])\n    return seq[k]\n",
    ]),
    ("abs_value", [
        "def abs_branch(x):\n    if x < 0:\n        return -x\n    return x\n",
        "def abs_builtin(n):\n    return abs(n)\n",
        "def abs_ternary(val):\n    return -val if val < 0 else val\n",
        "def magnitude(num):\n    return num if num >= 0 else 0 - num\n",
    ]),
    ("count_frequency", [
        "def freq_if(items):\n    counts = {}\n    for x in items:\n        if x in counts:\n            counts[x] += 1\n        else:\n            counts[x] = 1\n    return counts\n",
        "def freq_get(values):\n    table = {}\n    for v in values:\n        table[v] = table.get(v, 0) + 1\n    return table\n",
        "def tally(arr):\n    out = {}\n    for elem in arr:\n        if elem not in out:\n            out[elem] = 0\n        out[elem] += 1\n    return out\n",
        "def histogram(seq):\n    freq = {}\n    i = 0\n    while i < len(seq):\n        key = seq[i]\n        freq[key] = freq.get(key, 0) + 1\n        i += 1\n    return freq\n",
    ]),
    ("reverse_list", [
        "def rev_slice(arr):\n    return arr[::-1]\n",
        "def rev_loop(items):\n    out = []\n    for i in range(len(items) - 1, -1, -1):\n        out.append(items[i])\n    return out\n",
        "def rev_builtin(values):\n    return list(reversed(values))\n",
        "def rev_while(seq):\n    res = []\n    idx = len(seq) - 1\n    while idx >= 0:\n        res.append(seq[idx])\n        idx -= 1\n    return res\n",
    ]),
    ("is_palindrome", [
        "def pal_slice(s):\n    return s == s[::-1]\n",
        "def pal_two_ptr(text):\n    left, right = 0, len(text) - 1\n    while left < right:\n        if text[left] != text[right]:\n            return False\n        left += 1\n        right -= 1\n    return True\n",
        "def pal_loop(word):\n    n = len(word)\n    for i in range(n // 2):\n        if word[i] != word[n - 1 - i]:\n            return False\n    return True\n",
        "def pal_rev(chars):\n    return list(chars) == list(reversed(chars))\n",
    ]),
    ("square_list", [
        "def sq_loop(nums):\n    out = []\n    for n in nums:\n        out.append(n * n)\n    return out\n",
        "def sq_comp(values):\n    return [v ** 2 for v in values]\n",
        "def sq_map(arr):\n    return list(map(lambda x: x * x, arr))\n",
        "def sq_while(items):\n    res = []\n    i = 0\n    while i < len(items):\n        res.append(items[i] * items[i])\n        i += 1\n    return res\n",
    ]),
    ("count_vowels", [
        "def vowels_loop(text):\n    total = 0\n    for ch in text.lower():\n        if ch in 'aeiou':\n            total += 1\n    return total\n",
        "def vowels_sum(s):\n    return sum(1 for c in s.lower() if c in 'aeiou')\n",
        "def vowels_len(word):\n    return len([c for c in word if c in 'aeiouAEIOU'])\n",
        "def vowels_while(chars):\n    count = 0\n    i = 0\n    while i < len(chars):\n        if chars[i].lower() in ('a', 'e', 'i', 'o', 'u'):\n            count += 1\n        i += 1\n    return count\n",
    ]),
    ("gcd", [
        "def gcd_iter(a, b):\n    while b != 0:\n        a, b = b, a % b\n    return abs(a)\n",
        "def gcd_rec(x, y):\n    if y == 0:\n        return abs(x)\n    return gcd_rec(y, x % y)\n",
        "def greatest_divisor(m, n):\n    m, n = abs(m), abs(n)\n    while n:\n        rem = m % n\n        m = n\n        n = rem\n    return m\n",
    ]),
    ("flatten_2d", [
        "def flat_loop(matrix):\n    out = []\n    for row in matrix:\n        for item in row:\n            out.append(item)\n    return out\n",
        "def flat_comp(grid):\n    return [cell for row in grid for cell in row]\n",
        "def flat_extend(rows):\n    res = []\n    for r in rows:\n        res.extend(r)\n    return res\n",
    ]),
    ("count_positive", [
        "def pos_count(nums):\n    cnt = 0\n    for n in nums:\n        if n > 0:\n            cnt += 1\n    return cnt\n",
        "def count_gt_zero(values):\n    return sum(1 for v in values if v > 0)\n",
        "def positive_len(arr):\n    return len([x for x in arr if x > 0])\n",
    ]),
    ("power_int", [
        "def pow_loop(base, exp):\n    res = 1\n    for _ in range(exp):\n        res *= base\n    return res\n",
        "def pow_builtin(x, n):\n    return x ** n\n",
        "def pow_rec(b, e):\n    if e == 0:\n        return 1\n    return b * pow_rec(b, e - 1)\n",
    ]),
]

VALID_FAMILIES: list[tuple[str, list[str]]] = [
    ("deduplicate", [
        "def dedup_loop(items):\n    out = []\n    for x in items:\n        if x not in out:\n            out.append(x)\n    return out\n",
        "def dedup_dict(values):\n    return list(dict.fromkeys(values))\n",
        "def dedup_seen(seq):\n    seen = set()\n    res = []\n    for v in seq:\n        if v not in seen:\n            seen.add(v)\n            res.append(v)\n    return res\n",
    ]),
    ("contains_item", [
        "def contains_loop(values, target):\n    for v in values:\n        if v == target:\n            return True\n    return False\n",
        "def has_element(items, needle):\n    return needle in items\n",
        "def search_while(arr, key):\n    i = 0\n    while i < len(arr):\n        if arr[i] == key:\n            return True\n        i += 1\n    return False\n",
    ]),
    ("mean_list", [
        "def mean_builtin(nums):\n    return sum(nums) / len(nums)\n",
        "def average_loop(values):\n    total = 0\n    count = 0\n    for v in values:\n        total += v\n        count += 1\n    return total / count\n",
        "def calc_avg(arr):\n    s = 0\n    for x in arr:\n        s = s + x\n    return s / len(arr)\n",
    ]),
    ("clamp_value", [
        "def clamp_if(x, lo, hi):\n    if x < lo:\n        return lo\n    if x > hi:\n        return hi\n    return x\n",
        "def clamp_minmax(val, low, high):\n    return max(low, min(high, val))\n",
        "def bound_num(n, a, b):\n    if n > b:\n        return b\n    elif n < a:\n        return a\n    return n\n",
    ]),
    ("is_prime", [
        "def prime_loop(n):\n    if n < 2:\n        return False\n    for d in range(2, int(n ** 0.5) + 1):\n        if n % d == 0:\n            return False\n    return True\n",
        "def prime_while(num):\n    if num <= 1:\n        return False\n    k = 2\n    while k * k <= num:\n        if num % k == 0:\n            return False\n        k += 1\n    return True\n",
        "def prime_all(x):\n    if x < 2:\n        return False\n    return all(x % i != 0 for i in range(2, int(x ** 0.5) + 1))\n",
    ]),
    ("dot_product", [
        "def dot_zip(a, b):\n    return sum(x * y for x, y in zip(a, b))\n",
        "def dot_loop(u, v):\n    total = 0\n    for i in range(len(u)):\n        total += u[i] * v[i]\n    return total\n",
        "def inner_prod(left, right):\n    acc = 0\n    idx = 0\n    while idx < len(left):\n        acc = acc + left[idx] * right[idx]\n        idx += 1\n    return acc\n",
    ]),
    ("prefix_sums", [
        "def prefix_loop(nums):\n    out = []\n    running = 0\n    for n in nums:\n        running += n\n        out.append(running)\n    return out\n",
        "def cumsum_while(arr):\n    res = []\n    total = 0\n    i = 0\n    while i < len(arr):\n        total = total + arr[i]\n        res.append(total)\n        i += 1\n    return res\n",
        "def running_total(values):\n    ans = []\n    s = 0\n    for v in values:\n        s = s + v\n        ans.append(s)\n    return ans\n",
    ]),
    ("all_positive", [
        "def all_pos_loop(nums):\n    for n in nums:\n        if n <= 0:\n            return False\n    return True\n",
        "def all_pos_builtin(values):\n    return all(v > 0 for v in values)\n",
        "def check_positive(arr):\n    i = 0\n    while i < len(arr):\n        if arr[i] <= 0:\n            return False\n        i += 1\n    return True\n",
    ]),
]

TEST_FAMILIES: list[tuple[str, list[str]]] = [
    ("binary_search", [
        "def bsearch_iter(arr, target):\n    lo, hi = 0, len(arr) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n        if arr[mid] == target:\n            return mid\n        if arr[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1\n",
        "def find_sorted(nums, key):\n    left = 0\n    right = len(nums) - 1\n    while left <= right:\n        center = left + (right - left) // 2\n        val = nums[center]\n        if val == key:\n            return center\n        elif val < key:\n            left = center + 1\n        else:\n            right = center - 1\n    return -1\n",
        "def bsearch_step(values, item):\n    start, end = 0, len(values) - 1\n    while start <= end:\n        m = (start + end) >> 1\n        if values[m] == item:\n            return m\n        if values[m] > item:\n            end = m - 1\n        else:\n            start = m + 1\n    return -1\n",
    ]),
    ("word_lengths", [
        "def lengths_loop(words):\n    out = []\n    for w in words:\n        out.append(len(w))\n    return out\n",
        "def lengths_comp(tokens):\n    return [len(t) for t in tokens]\n",
        "def lengths_map(items):\n    return list(map(len, items))\n",
    ]),
    ("invert_dict", [
        "def invert_loop(mapping):\n    out = {}\n    for k, v in mapping.items():\n        out[v] = k\n    return out\n",
        "def invert_comp(table):\n    return {val: key for key, val in table.items()}\n",
        "def swap_kv(d):\n    res = {}\n    for key in d:\n        res[d[key]] = key\n    return res\n",
    ]),
    ("sum_of_squares", [
        "def sum_sq_loop(nums):\n    total = 0\n    for n in nums:\n        total += n * n\n    return total\n",
        "def sum_sq_gen(values):\n    return sum(v * v for v in values)\n",
        "def sum_sq_while(arr):\n    acc = 0\n    i = 0\n    while i < len(arr):\n        acc = acc + arr[i] ** 2\n        i += 1\n    return acc\n",
    ]),
    ("is_sorted_asc", [
        "def sorted_loop(arr):\n    for i in range(len(arr) - 1):\n        if arr[i] > arr[i + 1]:\n            return False\n    return True\n",
        "def sorted_all(nums):\n    return all(nums[i] <= nums[i + 1] for i in range(len(nums) - 1))\n",
        "def sorted_cmp(values):\n    return list(values) == sorted(values)\n",
    ]),
    ("merge_sorted", [
        "def merge_two_ptr(a, b):\n    out = []\n    i = j = 0\n    while i < len(a) and j < len(b):\n        if a[i] <= b[j]:\n            out.append(a[i])\n            i += 1\n        else:\n            out.append(b[j])\n            j += 1\n    out.extend(a[i:])\n    out.extend(b[j:])\n    return out\n",
        "def merge_sorted_builtin(left, right):\n    return sorted(list(left) + list(right))\n",
        "def combine_ordered(xs, ys):\n    res = []\n    p, q = 0, 0\n    while p < len(xs) and q < len(ys):\n        if xs[p] < ys[q]:\n            res.append(xs[p])\n            p += 1\n        else:\n            res.append(ys[q])\n            q += 1\n    while p < len(xs):\n        res.append(xs[p])\n        p += 1\n    while q < len(ys):\n        res.append(ys[q])\n        q += 1\n    return res\n",
    ]),
    ("count_occurrences", [
        "def count_target_loop(items, target):\n    cnt = 0\n    for x in items:\n        if x == target:\n            cnt += 1\n    return cnt\n",
        "def count_target_sum(values, needle):\n    return sum(1 for v in values if v == needle)\n",
        "def count_target_method(seq, elem):\n    return list(seq).count(elem)\n",
    ]),
    ("triangular_sum", [
        "def tri_loop(n):\n    total = 0\n    for k in range(1, n + 1):\n        total += k\n    return total\n",
        "def tri_formula(num):\n    return num * (num + 1) // 2\n",
        "def tri_builtin(m):\n    return sum(range(1, m + 1))\n",
    ]),
    ("any_negative", [
        "def any_neg_loop(nums):\n    for n in nums:\n        if n < 0:\n            return True\n    return False\n",
        "def any_neg_builtin(values):\n    return any(v < 0 for v in values)\n",
        "def has_negative(arr):\n    i = 0\n    while i < len(arr):\n        if arr[i] < 0:\n            return True\n        i += 1\n    return False\n",
    ]),
]


def build_python_splits(seed: int = 42, neg_per_pos: int = 3):
    """Build strictly problem-disjoint (functions, pairs) for train, valid, test."""
    functions: dict[str, str] = {}
    splits: dict[str, list[tuple[str, str, int]]] = {}
    rng = random.Random(seed)

    for split_name, families in [("train", TRAIN_FAMILIES), ("valid", VALID_FAMILIES), ("test", TEST_FAMILIES)]:
        fam_ids: list[tuple[str, list[str]]] = []
        for fam_name, impls in families:
            ids = []
            for idx, code in enumerate(impls):
                fid = f"py:{split_name}:{fam_name}:{idx}"
                functions[fid] = code
                ids.append(fid)
            fam_ids.append((fam_name, ids))

        positives = []
        for _, ids in fam_ids:
            for a, b in itertools.combinations(ids, 2):
                positives.append((a, b, 1))

        all_negatives = []
        for (f1, ids1), (f2, ids2) in itertools.combinations(fam_ids, 2):
            for a in ids1:
                for b in ids2:
                    all_negatives.append((a, b, 0))

        rng.shuffle(all_negatives)
        # Keep deterministic balanced evaluation ratio in valid/test, richer negatives in train
        max_neg = min(len(all_negatives), len(positives) * neg_per_pos)
        rows = positives + all_negatives[:max_neg]
        rng.shuffle(rows)
        splits[split_name] = rows

    return functions, splits
