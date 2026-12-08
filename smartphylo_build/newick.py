"""
Small Newick reader/writer (standard library only, so it also works in the frozen Windows app).

Used to
- strip support labels from internal nodes before a tree goes to Augur or EPA-ng,
- carry IQ-TREE support values (SH-aLRT/UFBoot) onto the time tree by matching clades,
- mark new samples with [&new_sample="new"] for SmartPhylo View.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterator, List, Optional, Tuple


@dataclass
class Node:
    name: str = ""                  # tip name, or the label after ")" for an internal node
    length: Optional[str] = None    # kept as text so lengths are written back unchanged
    comment: str = ""               # a [...] comment, kept as it was
    children: List["Node"] = field(default_factory=list)

    def is_tip(self) -> bool:
        return not self.children

    def walk(self) -> Iterator["Node"]:
        stack = [self]
        while stack:
            n = stack.pop()
            yield n
            stack.extend(reversed(n.children))

    def tips(self) -> List["Node"]:
        return [n for n in self.walk() if n.is_tip()]


def parse(text: str) -> Node:
    s = text.strip()
    if s.lower().startswith("#nexus"):
        m = re.search(r"tree\s+[^=]+=\s*(?:\[[^\]]*\]\s*)?(.*?;)", s, re.I | re.S)
        if not m:
            raise ValueError("No tree found in the NEXUS file")
        s = m.group(1)
    root = Node()
    cur = root
    stack: List[Node] = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "(":
            child = Node()
            cur.children.append(child)
            stack.append(cur)
            cur = child
            i += 1
        elif ch == ",":
            if not stack:
                raise ValueError(f"Newick: comma at top level (position {i})")
            child = Node()
            stack[-1].children.append(child)
            cur = child
            i += 1
        elif ch == ")":
            if not stack:
                raise ValueError(f"Newick: unbalanced ')' at position {i}")
            cur = stack.pop()
            i += 1
        elif ch == ":":
            j = i + 1
            while j < n and s[j] not in ",():;[":
                j += 1
            cur.length = s[i + 1:j].strip()
            i = j
        elif ch == "[":
            j = s.index("]", i)
            cur.comment += s[i:j + 1]
            i = j + 1
        elif ch in "'\"":
            j, name = i + 1, ""
            while j < n:
                if s[j] == ch:
                    if j + 1 < n and s[j + 1] == ch:
                        name += ch
                        j += 2
                        continue
                    break
                name += s[j]
                j += 1
            cur.name = name
            i = j + 1
        elif ch == ";":
            break
        elif ch.isspace():
            i += 1
        else:
            j = i
            while j < n and s[j] not in "():,;[":
                j += 1
            cur.name = s[i:j].strip()
            i = j
    if stack:
        raise ValueError("Newick: missing ')' — parentheses are not balanced")
    return root


def read(path: str) -> Node:
    with open(path, encoding="utf-8-sig") as fh:
        return parse(fh.read())


_SAFE = re.compile(r"^[^\s()\[\]':;,]+$")


def _q(name: str) -> str:
    if name == "" or _SAFE.match(name):
        return name
    return "'" + name.replace("'", "''") + "'"


def to_newick(root: Node, internal_labels: bool = True, comments: bool = True) -> str:
    out: List[str] = []

    def w(nd: Node):
        if nd.children:
            out.append("(")
            for k, c in enumerate(nd.children):
                if k:
                    out.append(",")
                w(c)
            out.append(")")
            if internal_labels:
                out.append(_q(nd.name))
        else:
            out.append(_q(nd.name))
        if comments and nd.comment:
            out.append(nd.comment)
        if nd.length is not None and nd.length != "":
            out.append(":" + nd.length)

    w(root)
    return "".join(out) + ";\n"


def write(root: Node, path: str, **kw) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(to_newick(root, **kw))


def tip_names(path: str) -> List[str]:
    return [t.name for t in read(path).tips()]


# ------------------------------------------------------------------ steps used by the pipeline
def strip_internal_labels(src: str, dst: str) -> str:
    """Write a copy without internal node labels or comments (Augur and EPA-ng want a plain tree)."""
    root = read(src)
    write(root, dst, internal_labels=False, comments=False)
    return f"Wrote {dst} ({len(root.tips())} tips, internal labels removed)"


def parse_support(label: str) -> Optional[List[float]]:
    """'95.3/99' → [95.3, 99.0]; '87' → [87.0]; anything else → None."""
    if not label:
        return None
    parts = label.split("/")
    try:
        return [float(p) for p in parts]
    except ValueError:
        return None


def _clade_key(tipset: FrozenSet[str], universe: FrozenSet[str], anchor: str) -> FrozenSet[str]:
    """The same split is found whichever way the tree is rooted: use the side without the anchor tip."""
    return frozenset(universe - tipset) if anchor in tipset else tipset


def _clades(root: Node, keep: FrozenSet[str]) -> List[Tuple[Node, FrozenSet[str]]]:
    res: List[Tuple[Node, FrozenSet[str]]] = []
    sets: Dict[int, FrozenSet[str]] = {}
    for nd in reversed(list(root.walk())):      # children before parents
        if nd.is_tip():
            sets[id(nd)] = frozenset([nd.name]) & keep
        else:
            s: FrozenSet[str] = frozenset().union(*(sets.pop(id(c)) for c in nd.children))
            sets[id(nd)] = s
            res.append((nd, s))
    return res


SUPPORT_NAMES = {2: ("sh_alrt", "ufboot"), 1: ("support",)}


def support_node_data(support_tree: str, target_tree: str, out_json: str) -> str:
    """Copy support values from an IQ-TREE tree onto the nodes of another tree (e.g. the time tree)
    with the same tips. Writes an Augur node-data JSON keyed by the target's internal node names."""
    src, dst = read(support_tree), read(target_tree)
    common = frozenset(t.name for t in src.tips()) & frozenset(t.name for t in dst.tips())
    if len(common) < 4:
        raise ValueError("The trees share fewer than 4 tips — can't match clades")
    anchor = min(common)
    values: Dict[FrozenSet[str], List[float]] = {}
    n_vals = 0
    for nd, s in _clades(src, common):
        v = parse_support(nd.name)
        if v is None or len(s) < 2 or len(s) > len(common) - 2:
            continue
        values.setdefault(_clade_key(s, common, anchor), v)
        n_vals = max(n_vals, len(v))
    if not values:
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump({"nodes": {}}, fh)
        return f"No support values in {support_tree} — nothing to carry over"
    names = SUPPORT_NAMES.get(n_vals, tuple(f"support_{k + 1}" for k in range(n_vals)))
    nodes: Dict[str, Dict[str, float]] = {}
    matched = total = 0
    for nd, s in _clades(dst, common):
        if not nd.name or len(s) < 2 or len(s) > len(common) - 2:
            continue
        total += 1
        v = values.get(_clade_key(s, common, anchor))
        if v is None:
            continue
        matched += 1
        nodes[nd.name] = {k: (int(x) if float(x).is_integer() else x) for k, x in zip(names, v)}
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump({"nodes": nodes, "support_names": list(names)}, fh, indent=1)
    return f"Support values matched on {matched} of {total} clades ({', '.join(names)}) → {out_json}"


def annotate_tips(src: str, dst: str, attrs: Dict[str, Dict[str, object]]) -> str:
    """Copy a tree, adding [&key=value,...] after the named tips (SmartPhylo View reads these)."""
    root = read(src)
    k = 0
    for t in root.tips():
        a = attrs.get(t.name)
        if not a:
            continue
        parts = []
        for key, val in a.items():
            parts.append(f'{key}="{val}"' if isinstance(val, str) else f"{key}={val}")
        t.comment = "[&" + ",".join(parts) + "]"
        k += 1
    write(root, dst)
    return f"Wrote {dst} ({k} tips annotated)"
