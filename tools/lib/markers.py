"""The markers in src/: one comment line per function says where it lives in c2.dll and how far it is.

  // @ 0x101d6c70 exact                       byte for byte the original
  // @ 0x10160c40 layout                      the same up to where the blocks stand (docs/acceptance.md)
  // @ 0x1004cd00 forced 0,3,1,4,2            byte-exact once c2 is made to place the blocks in this order
  // @ 0x10153c20 forced 0,3,1,5,7,2/4,6; reg * ecx
                                              ... and to make these other choices (c2force lines without the function)
  // @ 0x100421e0 open regalloc: two values swapped in the second loop
  // @ 0x1006d150 open 86% frame: ...          86% of the original's instructions are in ours (order, registers and
                                              offsets left out: tools/check.py closeness); check.py --record writes it

A file may start with `// build: ...` lines that choose how it is compiled (tools/lib/build.py).
"""
import os, re

from target import ROOT

LINE = re.compile(r"^\s*//\s*@\s*0x([0-9a-fA-F]{8})\s+(exact|forced|layout|open)\b[ \t]*(.*?)\s*$", re.M)
ANY = re.compile(r"^\s*//\s*@\s*(.*)$", re.M)
ORDER = re.compile(r"0(,\d+)*(/\d+(,\d+)*)?")          # a forced marker's block order; after a slash, the cold blocks
# c2force kinds a forced marker may name besides the block order: choices c2 itself makes among equivalent code. Not
# fpreg (x87 precision) or conv (a calling convention: callers would have to change too). docs/acceptance.md
KINDS = ("reg", "slot", "spill", "unspill", "swap", "order", "hold", "prio", "corder", "cwidth", "csplit", "cjoin", "sswap",
         "scratch", "speed", "inline", "tailmerge", "codemotion", "blockmove", "headmerge", "ftail", "crossjump",
         "copyprop", "cse")


def forced_parts(note):
    """(block order or "", [other lines, `KIND ARGS`]) of a forced marker, or None when it is not one."""
    parts = [x.strip() for x in note.split(";")]
    order = parts[0] if parts and ORDER.fullmatch(parts[0]) else ""
    rest = parts[1:] if order else parts
    if not (order or rest) or any(not x or x.split()[0] not in KINDS for x in rest):
        return None
    return order, rest
SOURCES = (".cpp", ".c")
PERCENT = re.compile(r"^(\d{1,3})%(?:\s+|$)")


def percent(note):
    """The closeness an open marker records (`open 36% frame: ...`), or None."""
    m = PERCENT.match(note or "")
    return int(m.group(1)) if m else None


def without_percent(note):
    return PERCENT.sub("", note or "", count=1)


def source_files(root=ROOT):
    out = []
    for d, _s, fs in os.walk(os.path.join(root, "src")):
        out += [os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/") for f in fs if f.endswith(SOURCES)]
    return sorted(out)


def parse(text):
    """[(va, state, note)] of one file, and the marker lines that make no sense."""
    good = [(int(m.group(1), 16), m.group(2), m.group(3)) for m in LINE.finditer(text)]
    bad = [m.group(0).strip() for m in ANY.finditer(text) if not LINE.match(m.group(0))]
    bad += ["// @ 0x%08x forced: give the block order and the other forced lines, as tools/prove_layout.py of c2scope "
            "writes them (kinds: %s)" % (va, " ".join(KINDS))
            for va, state, note in good if state == "forced" and forced_parts(note) is None]
    return good, bad


def read(root=ROOT):
    """{va: (state, note, file)} for the whole tree, and a list of problems. One function, one marker: when two files
    mark one, that is a problem — a better match overwrites the older attempt in place, it never stands beside it."""
    out, problems = {}, []
    for p in source_files(root):
        good, bad = parse(open(os.path.join(root, p), encoding="utf-8", errors="replace").read())
        problems += ["%s: cannot read this marker: %s" % (p, b) for b in bad]
        for va, state, note in good:
            if va in out:
                problems.append("%s: 0x%08x is already in %s, as %s (one function, one marker: overwrite the old "
                                "attempt in place, or delete one of the two)" % (p, va, out[va][2], out[va][0]))
                continue
            out[va] = (state, note, p)
    return out, problems


def set_state(path, va, state, note=""):
    s = open(path, encoding="utf-8").read()
    new = re.sub(r"(?mi)^(\s*//\s*@\s*)0x%08x\s+(?:exact|forced|layout|open)\b.*$" % va,
                 lambda m: "%s0x%08x %s%s" % (m.group(1), va, state, " " + note if note else ""), s)
    if new != s:
        open(path, "w", encoding="utf-8", newline="").write(new)
