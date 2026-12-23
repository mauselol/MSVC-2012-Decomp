# Contributing

For people and for AI agents. The work is: pick a function of `c2.dll`, write C++ that compiles to the same code, show
that it does, open a pull request.

## Once

See *Start* in [`README.md`](README.md). `python3 tools/setup.py --check` says whether everything is in place.

## The loop

1. **Pick.** `python3 tools/task.py` lists functions, first the code that decides what compiled code looks like
   (register allocation, scheduling, global optimisation, lowering, peepholes), then by size. `--easy` shows only
   functions that can come out byte-exact without the profile. `--open` shows ones somebody started, with a note on what
   still differs.
2. **Read.** `python3 tools/task.py <address or name>` prints the object file, the disassembly with the names of what it
   calls, and whether the 2005 or 2008 compiler had a function of that name. Also read its neighbours in `src/` and the
   headers in `src/include/`.
3. **Claim.** Open a draft pull request early with a line `claim: 0x100c6910 0x100c8770` in its text. Those functions
   then disappear from everybody else's list. Put 10 to 50 functions into one pull request. A claim nobody has
   worked on for 7 days is free again. A function your pull request adds a marker for is claimed too, with or
   without the claim line. A function that main has only as an attempt (open, layout or forced) may still be
   improved: overwrite the old attempt in place — your marker and body replace its marker and body, in the same
   file. One function, one marker: two files may never mark the same function, not even while the pull request is
   open. If main gained an attempt for it while your pull request was open, delete the old one when you rebase.
4. **Write.** Files go to `src/<object file>/<topic>.cpp`. Above each function stands its marker:
   `// @ 0x100c6910 open`. Declare the function exactly as its public name says (`python3 tools/task.py` prints the
   mangled name; `work/vc11/bin/undname.exe` under wine reads it out). Free functions are `__fastcall` by default.
5. **Compare.** `python3 tools/check.py 0x100c6910`. `DIFFERS` is followed by the first difference and both listings,
   the original on the left. Look up the difference in [`docs/codegen.md`](docs/codegen.md). Experiments can stay
   outside `src/`: `--file work/scratch/a.cpp`. `--try` runs the other ways to compile. What you learn about one
   function goes in its marker note or your pull request's description, not in `docs/codegen.md` (*Documentation*
   below says what belongs there).
6. **Record.** `--record` writes the result into the marker (`exact` or `layout`; for one that still differs, how
   close it is: `open 86% frame: ...`, see *Closer counts* below).
   A `layout` function can be proven and then counts: see *Forcing* below.
7. **Bookkeeping.** `python3 tools/manifests.py` writes each directory's `manifest.txt` (byte-exact), `forced.txt`,
   `nonmatching.txt` (whole bodies, not byte-exact) and `partial.txt` (bodies that are not the whole function yet) from
   the markers, as spore-decomp keeps them. Never edit them by hand; the gate fails when they are out of date.
8. **Before the pull request is marked ready:** `python3 tools/ci/gate.py` must say `PASSED`.
9. **Mark it ready.** When your functions are done, take the pull request out of draft (`gh pr ready <number>`, or
   *Ready for review* on GitHub). A draft is only a claim: it is never reviewed or merged, however finished the
   work in it is. Don't leave finished work in draft, and don't wait for 50 functions if you are stopping.

**Stuck?** Force the choice that differs (*Forcing* below): it tells you whether that choice is all that is wrong.
After 10 honest tries, stop. Leave the function in `src/` as `open` with a note that starts with one
word for the cause: `regalloc:`, `schedule:`, `frame:`, `inline:`, `layout:`, `type:` or `other:`; or `partial:` when the
body is not the whole function yet (it then goes to `partial.txt`). Run `check.py --record` on it so the marker
also says how close it is. A pull request that only adds or improves notes is welcome. A pull request that changes code
needs at least one new match, or an open function that came measurably closer (*Closer counts*).

### Closer counts

`check.py` scores a function that still differs: the share of the original's instructions that are also in yours,
with registers, memory offsets, branch targets and the order left out (those follow from choices c2 makes, which forcing
and block order deal with). `--record` writes it at the start of the note: `// @ 0x1006d150 open 86% frame: ...`. The
check recomputes every recorded figure, as it does for `exact`, so a figure has to be true.

A pull request whose functions are not new matches still passes when one of them got closer:

* an open function at least **2 points** above its figure on main, or
* a **first whole body** (not `partial:`) for a function that had no marker on main, at **50%** or more.

A figure may not drop below main's (a shared header that makes another function worse fails, as a lost match does).

## Forcing: c2force

The same source can come out differently because the compiler chose another register, stack slot, instruction order or
block order. `c2force` makes those choices for it: it runs the real 17.00.61030 compiler with a small DLL loaded into
it, and overrides one decision at the point where `c2.dll` takes it. It never edits the output. Use it

* to **prove a `layout` function**, so that it counts as done;
* to **find out what is wrong** with an open one: if forcing one register makes it match, the source is right but for
  whatever decides that register. If forcing does not help, the source itself is wrong. Either is worth a note.

A forced build is evidence, not a match: what you commit is plain source, and `exact` always means the ordinary compiler.

### Where it is

In [c2scope](https://github.com/NoahBPeterson/c2scope), a repository of its own: `tools/c2force.py` (any source file),
`tools/prove_layout.py` (functions of this project), and the manual,
[`docs/c2/c2force.md`](https://github.com/NoahBPeterson/c2scope/blob/main/docs/c2/c2force.md), section "cl 17.00 (Visual
C++ 2012)". Put it next to this repository:

```sh
git clone https://github.com/NoahBPeterson/c2scope ../c2scope && cd ../c2scope
uv sync
uv run tools/c2stage_vs2012.py --x86 ../MSVC-2012-Decomp/work/vc11
uv run tools/c2build.py setup --c2 17.00-x86
```

It needs [uv](https://docs.astral.sh/uv/), wine (not on Windows), and this project's `python3 tools/setup.py` first: the
compiler it downloads from Microsoft is all c2force needs, with no other Visual Studio and no Windows SDK (if
`work/vc11/lib` is missing, run that setup again). `c2.dll` is a 32-bit program, so `17.00-x86` is the compiler to force
for this project. (`--c2 17.00` is the one that makes x64 code, for programs built with the DLL we are decompiling.)

### Prove a layout function

```sh
uv run tools/prove_layout.py                       # every layout and forced function
uv run tools/prove_layout.py 0x1004cd00 --record   # one; writes `forced 0,3,1,4,2` into its marker when proven
uv run tools/prove_layout.py 0x10153c20 --force layout:0,3,1,5,7,2/4,6 --force 'reg:*=ecx' --record
                                                   # byte-exact only with more choices forced: all go into the marker
```

It reads the block order off the original, forces it, and asks this project's own check whether the result is
byte-exact. The numbers in the marker are our blocks in the original's order; after a slash, the ones in the cold area.
The pull-request check runs the same command on every new or changed `forced` marker (c2scope at a fixed commit, set up
from the compiler files it already has) and fails unless each one is byte-exact with its lines forced. Functions with rare blocks moved away work too: the comparison joins the cold piece.
A marker may carry other c2force lines after the order (`forced 0,3,1,5,7,2/4,6; reg * ecx`): registers, spills,
instruction order, inlining and the other choices the profile steers count; `fpreg` and `conv` do not
(`docs/acceptance.md`). Files with `// build: ltcg` work the same way: the forcing happens in the traced link.

### Force anything in one function

```sh
uv run tools/prove_layout.py 0x100c8770 --force 'reg:*=esi'          # lists every value's name and register
uv run tools/prove_layout.py 0x100c8770 --force reg:r=eax --force reg:root=ecx
```

It builds the function with this project's options, says what the compiler did with each line, and compares with the original
before and after. `--force` can be repeated. Each line ends in one of:

* `applied`; `same`: the compiler had chosen that already;
* `refused`, with the reason: the choice would give wrong code, or the name does not exist;
* `not reached`: the compiler never came to that decision, often a wrong name or number.

| what | `--force` | finding names and numbers |
|---|---|---|
| block order; cold blocks after `/` | `layout:0,3,1,4,2`, `layout:*/4,7` (`*`: the rest) | `blocks:` |
| the function for speed or for size | `speed:on`, `speed:off` | |
| a call inlined or not | `inline:?f@@YAHH@Z=yes`, `...#2=no` (second call) | `inlinelog:` (decorated names) |
| register of a variable or temporary | `reg:VAR=esi`, `reg:t164=eax` | `reg:*=esi` |
| spilled, or kept in a register | `spill:VAR`, `unspill:VAR` | `reg:*=esi` |
| which value gets its register first | `prio:VAR=first`, `last`, or a place | `reg:*=esi` |
| x87 value on the stack or in memory | `fpreg:VAR=st`, `fpreg:VAR=mem` | |
| stack slot; two swapped | `slot:VAR=-8`, `sswap:A=B` | a wrong name lists them, if the function has any |
| order, width of stack slots | `corder:A<B`, `cwidth:VAR=8` | the same |
| two variables in one slot, or not | `cjoin:A=B`, `csplit:VAR` | the same |
| instruction order | `order:0:5<3`, `hold:0:5<3` (region 0: node 5 before 3) | no list: count from 0 |
| operands of an expression swapped | `swap:0` (the first sort) | no list: count from 0 |
| shared values, copies, merged or moved code | `cse:SITE=off`, `copyprop:`, `ftail:`, `tailmerge:`, `headmerge:`, `crossjump:`, `codemotion:`, `blockmove:` | `flowlog:` prints the sites, such as `L3#2`; `call 0` there means the compiler declined it anyway |
| an argument nobody reads dropped from the calls | `conv:CALLEE=dead=1` (counted from 0) | |
| float arguments of the calls in xmm registers | `conv:CALLEE=sse` | |

The first three, with the registers, are what a recorded profile changes. The manual has the rules of each kind.

### With a file of your own

```sh
uv run tools/c2force.py --c2 17.00-x86 test.cpp --func f --force blocks: -- /O1 /Oy- /GS- /arch:IA32
uv run tools/c2force.py --c2 17.00-x86 test.cpp --func f --force spill:x --run driver.cpp -- /O1
```

`--run` links the plain and the forced version with a driver and compares what they print (`-`: the file has its own
`main`). `--asm-vs FILE` compares with a disassembly, `--write-directives FILE` saves the lines that applied, and
`--directives FILE` reads them back.

## How names are checked

The comparison does not only look at bytes. Every address in your build has to mean what the address in the original
means:

* a function or global with a public name: use that name;
* anything without a public name: put its address into the name. `sub_1005ee40` is a function, `g_103f9978` a global,
  `tls_1073c` a thread-local variable at offset 0x1073c of the thread's block. Most of the compiler's state is
  thread-local: `mov eax, fs:[0x2c]`, then an offset. Write `extern __declspec(thread) int tls_1073c;`. When you know
  what it is, say so in a comment.
* strings and constants: write them, they are compared by contents.

A number where the original has an address fails, and so does an address where it has a number.

## How files are compiled

`cl 17.00.61030 /O1 /Oy- /Gy /Gr /GS- /MD /EHsc /arch:IA32`. A line `// build: ...` at the top of the file adds
options (`tools/lib/build.py` has the list). `// build: ltcg` compiles with `/GL` and links the file by itself with
`/LTCG`, as the original was: use it when the original passes an argument nobody reads, or leaves one out. A function
does better when its callees are in the same file.

## Rules

* **C or C++ only.** No `__asm`, `_emit`, `naked`, raw bytes, or hand-placed sections; no `goto`. The check looks after
  macros have been expanded.
* **Readable source.** Members, not offsets; names that say what a thing is when you know it, and `field_14` when you
  do not. An odd spelling that is needed for the bytes gets a comment that says so.
* **Never commit** anything from Microsoft (DLLs, symbol files, headers, disassembly listings), or anything that comes
  from leaked or confidential source code. If you have seen such source, do not work on the parts it covers. What you
  may use: the DLL itself, its public symbol file, public documentation, and published papers and talks.
* **No code or data from the programs you are matching** (games or anything else), and no names or addresses of theirs.
* **Layouts are shared.** Changing a struct in `src/include/` rebuilds everything that includes it; every function that
  matched has to match still.
* Only files under `src/` are compiled from a pull request. Documentation is welcome too: see *Documentation* below.
  Changes to `tools/`, `data/` or `.github/` go into a pull request of their own, for a maintainer to read.
* Say in the pull request what wrote the code (a person, or which model).

## Documentation

Changes to `docs/` and to the `.md` files at the top (this file, `README.md`) are accepted, alone or in the same
pull request as your functions. The check does not compile documentation: a pull request that changes nothing else
passes at once, and a maintainer reads it before it is merged.

[`docs/codegen.md`](docs/codegen.md) is a reference of **general rules**, not a log. Adding to it is optional, and an
entry has to be one of:

* a source change that did the same thing to the code in **two or more functions** (name them), or
* a difference that **forcing proved** comes from one compiler decision (give the force line).

Write it as a rule (when you see this in the code, write that in the source), in the section it belongs to, not at the
end of the file; if a rule there already covers it, add your function to its examples instead of a new entry. Say
what you measured and what you only suspect. Something seen in one function only belongs in that function's marker
note or your pull request's description; a maintainer folds repeated ones into rules. Entries that don't fit are
taken out before merging.

## What the check does

`.github/workflows/match.yml` runs main's tools on the source files of the pull request: no forbidden constructs,
everything compiles, every `exact` and `layout` marker is true, every recorded closeness is true, nothing that matched
is lost, and something is new or closer (*Closer counts*). A
`layout` function can be merged but does not count as done until its block placement is proven, which makes it `forced`
(`docs/acceptance.md`); new `forced` markers are proven the same way, with c2scope's `tools/prove_layout.py`. The code is compiled, never run. Run `tools/ci/gate.py` and you have seen the same result.
