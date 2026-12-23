#!/usr/bin/env python3
"""Build every file in src/ and check every marker that claims a match.

  python3 tools/ci/gate.py                       everything in the tree
  python3 tools/ci/gate.py --base FILE           also against main's markers (written with --list on main):
                                                 nothing matched may be lost, and something has to be gained
  python3 tools/ci/gate.py --list FILE           only write the markers of this tree

Passes when every `exact` and `layout` marker is true, no function that had a match on main has fallen back, and at least
one function is new or has moved up (layout, forced, exact), or an open function has measurably come closer: an open
marker may record how close it is (`open 36% frame: ...`, tools/check.py --record), which is checked like the states.
It counts when it is at least STEP points above main's figure for that function, or, for a function main has no
marker for at all, when a whole body (not `partial:`) reaches FIRST percent. A `forced` marker says that the function is byte-exact with
the block order it gives forced inside c2 (and any other lines it names). This program has no patched c2: it checks that
the function is `layout` (with other lines: that it builds), and
fails on every new or changed claim unless --forced-proven says they were proven: the pull-request workflow runs c2scope's
tools/prove_layout.py on them first (docs/acceptance.md). A change that only touches comments (notes on open
functions) needs no new match. --notes-only says that the caller has seen that; --cleanup that a maintainer allowed it.
"""
import argparse, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "lib"), os.path.join(HERE, "..")]
import build, check, markers, target

ORDER = {"open": 0, "layout": 1, "forced": 2, "exact": 3}
STEP, FIRST = 2, 50          # points an open function has to gain over main; the least a first whole body has to reach


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base")
    ap.add_argument("--list")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--notes-only", action="store_true")
    ap.add_argument("--cleanup", action="store_true")
    ap.add_argument("--forced-proven", action="store_true",
                    help="a maintainer ran prove_layout.py on the new forced claims (label forced-proven)")
    ap.add_argument("--summary", help="append a table in Markdown to this file")
    a = ap.parse_args()
    marks, bad = markers.read()
    import manifests                     # the bookkeeping files of src/ follow the markers (tools/manifests.py)
    if not a.list:
        want = manifests.wanted()
        bad += ["%s: out of date with the markers: run python3 tools/manifests.py" % p for p in sorted(
            [p for p in manifests.existing() if p not in want] +
            [p for p, t in want.items() if not os.path.exists(os.path.join(target.ROOT, p))
             or open(os.path.join(target.ROOT, p), encoding="utf-8").read() != t])]
    if a.list:
        with open(a.list, "w") as f:
            json.dump({"%08x" % va: m[0] + (" " + m[1] if m[0] == "forced" else "") + (
                " %d%%" % markers.percent(m[1]) if m[0] == "open" and markers.percent(m[1]) is not None else "")
                for va, m in marks.items()}, f)
        return 0
    image = target.Image()
    files = sorted({m[2] for m in marks.values()})

    def compile_one(p):
        try:
            return p, build.build(p), None
        except build.BuildError as e:
            return p, None, str(e)
    built, t0, shown = {}, time.time(), 0
    print("compiling %d files, %d at a time" % (len(files), a.jobs), flush=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        for fut in as_completed([ex.submit(compile_one, p) for p in files]):
            p, o, e = fut.result()
            built[p] = (o, e)
            if e:
                print("  %s does not build" % p, flush=True)
            if len(built) == len(files) or time.time() - shown >= 20:     # a line at most every 20 s, and at the end
                shown = time.time()
                print("  %d of %d compiled (%d s)" % (len(built), len(files), shown - t0), flush=True)
    print("comparing %d functions with c2.dll" % len(marks), flush=True)
    true, near = {}, {}
    for p, (o, e) in built.items():
        if e:
            bad.append("%s does not build:\n%s" % (p, e))
    for va, (state, _note, p) in sorted(marks.items()):
        f = image.by_va.get(va)
        if not f or ":" in f.object:
            bad.append("%s: 0x%08x is not a function of this project" % (p, va))
            continue
        o = built[p][0]
        if not o:
            continue
        code = check.pick(image, o, f)
        if not code:
            bad.append("%s: nothing in the build is 0x%08x %s" % (p, va, f.name))
            continue
        verdict, why = check.judge(image, f, code)
        extra = state == "forced" and (markers.forced_parts(_note) or ("", []))[1]
        # a forced marker with lines besides the block order: no layout check can see it, a maintainer proves it
        true[va] = ("forced" if (verdict, state) == ("layout", "forced") or (extra and verdict == "differs") else
                    "open" if verdict == "differs" else verdict)
        claim = markers.percent(_note) if state == "open" else None
        if claim is not None and verdict == "differs":
            near[va] = check.closeness(image, f, code)
            if near[va] < claim:
                bad.append("%s: 0x%08x %s says %d%% but is %d%%: run tools/check.py --record"
                           % (p, va, check.short(f.name), claim, near[va]))
        if ORDER[true[va]] < ORDER[state]:
            bad.append("%s: 0x%08x %s is marked %s but is not:\n    %s" % (p, va, check.short(f.name), state, "\n    ".join(why[:3])))
        elif ORDER[true[va]] > ORDER[state]:
            print("%s: 0x%08x %s is %s, its marker says %s: run tools/check.py --record" % (p, va, check.short(f.name), true[va], state))
    new = better = claims = closer = []
    if a.base:
        full = {int(k, 16): v for k, v in json.load(open(a.base)).items()}
        base = {va: v.split()[0] for va, v in full.items()}
        claims = [va for va, m in sorted(marks.items()) if m[0] == "forced" and full.get(va) != "forced " + m[1]]
        for va, was in sorted(base.items()):
            now = marks.get(va, ("open",))[0]
            if ORDER[now] < ORDER[was]:
                bad.append("0x%08x was %s on main and is %s here" % (va, was, now if va in marks else "gone"))
        new = [va for va, m in marks.items() if ORDER[m[0]] and not ORDER[base.get(va, "open")] and ORDER[true.get(va, "open")] >= ORDER[m[0]]]
        better = [va for va, m in marks.items() if m[0] == true.get(va) and ORDER[base.get(va, "open")] and ORDER[m[0]] > ORDER[base[va]]]
        import manifests as _m
        was_pct = lambda va: int(full[va].split()[1].rstrip("%")) if va in full and full[va].startswith("open ") and full[va].split()[1].endswith("%") else None
        closer = []
        for va, (state, note, _p) in sorted(marks.items()):
            q = near.get(va)
            if state != "open" or q is None or markers.percent(note) is None:
                continue
            if va not in full and q >= FIRST and not _m.PARTIAL.match(markers.without_percent(note)):
                closer.append((va, None, markers.percent(note)))
            elif was_pct(va) is not None and markers.percent(note) >= was_pct(va) + STEP:
                closer.append((va, was_pct(va), markers.percent(note)))
            elif was_pct(va) is not None and markers.percent(note) < was_pct(va):
                bad.append("0x%08x was %d%% on main and is %d%% here" % (va, was_pct(va), markers.percent(note)))
        if claims and not a.forced_proven:
            bad.append("new or changed forced markers, not proven: %s. The pull-request check proves them with c2scope's "
                       "tools/prove_layout.py (or a maintainer does, with the label forced-proven)" % " ".join("0x%08x" % va for va in claims))
        if not (new or better or closer or a.notes_only or a.cleanup):
            bad.append("no function is new here: a pull request needs at least one new match, an open function at least "
                       "%d points closer than on main (a first whole body: %d%%), or has to change only comments" % (STEP, FIRST))
    n = lambda s: sum(1 for m in marks.values() if m[0] == s)
    print("%d exact, %d forced, %d layout, %d open; new here: %d, moved up: %d, closer: %d" % (
        n("exact"), n("forced"), n("layout"), n("open"), len(new), len(better), len(closer)))
    for va, was, now in closer:
        print("0x%08x %s: open, %s%d%%" % (va, check.short(image.by_va[va].name), "first body, " if was is None else "%d%% on main, now " % was, now))
    if claims:
        print(("proven by a maintainer (forced-proven): " if a.forced_proven else "not checked here, for a maintainer: prove_layout.py ")
              + " ".join("0x%08x" % va for va in claims))
    if a.summary:
        with open(a.summary, "a") as s:
            s.write("## %s\n\n" % ("Not yet" if bad else "Passed"))
            for va in sorted(new + better):
                f = image.by_va[va]
                s.write("- `0x%08x` `%s`: %s, %d bytes\n" % (va, check.short(f.name), marks[va][0], f.total))
            for va, was, now in closer:
                f = image.by_va[va]
                s.write("- `0x%08x` `%s`: open, %s%d%% of its instructions in ours, %d bytes\n" % (
                    va, check.short(f.name), "first whole body, " if was is None else "%d%% on main, now " % was, now, f.total))
            if claims:
                s.write("\n**Forced block orders, not checked here.** A maintainer runs c2scope's `tools/prove_layout.py %s`\n"
                        % " ".join("0x%08x" % va for va in claims))
            for b in bad:
                s.write("\n```\n%s\n```\n" % b.replace("```", "'''")[:2000])
    for b in bad:
        print("FAIL " + b)
    print("FAILED" if bad else "PASSED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
