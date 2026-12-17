#!/usr/bin/env python3
"""Check a Courtside lab without deploying anything.

    python tools/check_lab.py 05                     # every check
    python tools/check_lab.py 05 --only page,cli     # just these
    python tools/check_lab.py 05 --skip synth,lint   # all but these
    python tools/check_lab.py 05 -v                  # also list everything checked
    python tools/check_lab.py 05 --strict            # final pass: unknown stacks and unpublished parameters fail
    python tools/check_lab.py 05 --page draft.html   # check another HTML file as lab 05's page

Checks (docs/lab-contract.md, section 7):

  page        the lab page parses and follows section 8 of the contract (wrap-up, ready NN)
  references  every file, tool subcommand, stack, fault and output key the page names exists
  cli         every `aws` command on the page names a profile and is accepted by the AWS CLI's
              own parser and botocore's parameter validation; every --query compiles
  zsh         pasted blocks have no # comments; no $NAME:x (a zsh modifier); no list-holding variable is passed unsplit to a list option
  tsc         `tsc --noEmit` has no diagnostics in infra/lib/labNN/
  synth       `cdk synth` works clean, with -c solutions=true and once per fault
  lint        cfn-lint passes on every synthesized template
  billing     platform (Courtside-…) stacks hold nothing that bills while idle
  params      /courtside/… parameters read and published match the contract's table
  routes      the lab's shared-API routes exist, start with /api/, and its panel exists
  python      the lab's Python compiles, its tests pass, `tools/labNN.py --help` works,
              and its boto3 calls name real operations and parameters

Nothing here talks to AWS. The AWS CLI runs in-process inside its own interpreter with
sockets disabled, dummy credentials, an isolated HOME and config, and a hook that stops
every command at the moment it would send its first request (see CLI_HELPER below).
cdk, pytest and the lab's tool run with no credentials, a black-hole proxy and endpoint.

Exit status: 0 when every selected check passes, 1 when one fails, 2 on usage errors.
"""
from __future__ import annotations

import argparse
import concurrent.futures as futures
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
INFRA = REPO / "infra"
# The repository's own venv when it exists; otherwise whatever Python is running this script (CI, other layouts).
VENV_PY = REPO / ".venv" / "bin" / "python"
if not VENV_PY.exists():
    VENV_PY = Path(sys.executable)
WORK = Path(tempfile.gettempdir()) / "courtside-check"
CHECKS = ["page", "references", "cli", "zsh", "tsc", "synth", "lint", "billing", "params", "routes", "python"]
NO_STACK_LABS = {"13"}
# Labs a learner has run end to end on a real account: their pages carry the short Verified callout instead.
RUN_LABS = {"00", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"}
RUN_CALLOUT = '<div class="callout checkpoint"><span class="label">Verified</span><p>This lab has been run end to end on a real account.</p></div>'
PLACEHOLDER = "courtside-placeholder-0123456789abcdef0123456789abcdef"
BLACKHOLE = "http://127.0.0.1:1"
HELPER_VERSION = "4"


# =========================================================================== results

@dataclass
class Issue:
    where: str          # "path:line" or ""
    text: str           # the offending text
    message: str        # what is wrong

    def render(self, tag: str) -> str:
        head = f"  {tag} {self.where}" if self.where else f"  {tag}"
        out = head + (f"  {self.text}" if self.text else "")
        return out + f"\n         {self.message}"


@dataclass
class Result:
    name: str
    status: str = "PASS"            # PASS | FAIL | SKIP
    count: int = 0                  # how many things were checked
    failures: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    info: list = field(default_factory=list)
    checked: list = field(default_factory=list)
    note: str = ""
    seconds: float = 0.0

    def fail(self, where, text, message):
        self.failures.append(Issue(where, _clip(text), message))

    def warn(self, where, text, message):
        self.warnings.append(Issue(where, _clip(text), message))

    def finish(self):
        if self.status != "SKIP":
            self.status = "FAIL" if self.failures else "PASS"
        return self


def _clip(text: str, n: int = 160) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


def rel(path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO))
    except ValueError:
        return str(path)


# =========================================================================== subprocess

def safe_env(extra: dict | None = None, home: Path | None = None) -> dict:
    """Environment with no AWS credentials and nowhere to send a request."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AWS_", "CDK_"))}
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "NO_PROXY", "no_proxy", "ALL_PROXY"):
        env.pop(k, None)
    empty = WORK / "empty-aws-config"
    WORK.mkdir(parents=True, exist_ok=True)
    if not empty.exists():
        empty.write_text("")
    env.update({
        "AWS_CONFIG_FILE": str(empty),
        "AWS_SHARED_CREDENTIALS_FILE": str(empty),
        "AWS_EC2_METADATA_DISABLED": "true",
        "AWS_PAGER": "",
        "HTTPS_PROXY": BLACKHOLE,
        "HTTP_PROXY": BLACKHOLE,
        "https_proxy": BLACKHOLE,
        "http_proxy": BLACKHOLE,
        "PYTHONDONTWRITEBYTECODE": "1",
        "CDK_DISABLE_VERSION_CHECK": "1",
        "CDK_DISABLE_CLI_TELEMETRY": "true",
        "NO_COLOR": "1",
        "FORCE_COLOR": "0",
    })
    if home is not None:
        env["HOME"] = str(home)
    if extra:
        env.update(extra)
    return env


def run(cmd, cwd=REPO, timeout=120, env=None, stdin_text=None):
    """Run a command; never raises for a non-zero exit or a timeout."""
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env or safe_env(), input=stdin_text,
                           stdin=None if stdin_text is not None else subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, out, err + f"\n(timed out after {timeout}s)"
    except FileNotFoundError as exc:
        return 127, "", str(exc)


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


# =========================================================================== page parsing

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr",
        "path", "rect", "circle", "line", "polyline", "polygon", "ellipse", "stop", "use", "image"}
OPTIONAL_CLOSE = {"p", "li", "td", "th", "tr", "dt", "dd", "option", "thead", "tbody", "tfoot", "colgroup"}


@dataclass
class CodeBlock:
    lang: str
    text: str
    line: int          # line in the HTML file where the code text starts
    inline: bool       # <code> outside <pre>
    nocopy: bool = False   # <pre data-nocopy>: shown, not pasted


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, int]] = []
        self.structure_errors: list[tuple[int, str]] = []
        self.ids: dict[str, list[int]] = {}
        self.steps: list[tuple[str | None, int]] = []
        self.hrefs: list[tuple[str, str, int]] = []        # (tag, url, line)
        self.srcs: list[tuple[str, str, str, int]] = []    # (tag, attr, url, line)
        self.style_attrs: list[tuple[str, int]] = []
        self.colour_attrs: list[tuple[str, str, int]] = []
        self.body_attrs: dict = {}
        self.scripts: list[tuple[str, int]] = []
        self.styles: list[tuple[str, int]] = []
        self.blocks: list[CodeBlock] = []
        self.h2: list[tuple[str, int, str]] = []          # (text, line, id)
        self._pre_lang = None
        self._in_pre = 0
        self._code = None      # [text parts, line, inline, lang]
        self._script = None
        self._style = None
        self._h2 = None

    def _line_after_tag(self):
        line, _ = self.getpos()
        return line + (self.get_starttag_text() or "").count("\n")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        line = self.getpos()[0]
        if tag not in VOID:
            self.stack.append((tag, line))
        if "id" in a and a["id"]:
            self.ids.setdefault(a["id"], []).append(line)
        if tag == "body":
            self.body_attrs = a
        if tag == "li" and "step" in (a.get("class") or "").split():
            self.steps.append((a.get("id"), line))
        if "href" in a and a["href"] is not None:
            self.hrefs.append((tag, a["href"], line))
        for attr in ("src", "href", "xlink:href", "srcset", "poster", "data"):
            if a.get(attr) and tag in ("script", "link", "img", "source", "image", "use", "iframe", "video", "audio", "object", "embed"):
                self.srcs.append((tag, attr, a[attr], line))
        if a.get("style"):
            self.style_attrs.append((a["style"], line))
        for attr in ("fill", "stroke", "color", "stop-color", "bgcolor", "flood-color", "lighting-color"):
            if a.get(attr):
                self.colour_attrs.append((attr, a[attr], line))
        if tag == "pre":
            self._in_pre += 1
            self._pre_lang = a.get("data-lang") or ""
            self._pre_nocopy = "data-nocopy" in a
        if tag == "code":
            self._code = [[], self._line_after_tag(), self._in_pre == 0, self._pre_lang if self._in_pre else "inline"]
        if tag == "script" and not a.get("src"):
            self._script = [[], self._line_after_tag()]
        if tag == "style":
            self._style = [[], self._line_after_tag()]
        if tag == "h2":
            self._h2 = [[], line, a.get("id") or ""]

    def handle_startendtag(self, tag, attrs):
        # <x/>: treat as a start tag that closes itself
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        if tag == "code" and self._code is not None:
            text, start, inline, lang = self._code
            self.blocks.append(CodeBlock(lang or "", "".join(text), start, inline,
                                         nocopy=bool(self._in_pre and getattr(self, "_pre_nocopy", False))))
            self._code = None
        if tag == "pre":
            self._in_pre = max(0, self._in_pre - 1)
        if tag == "script" and self._script is not None:
            self.scripts.append(("".join(self._script[0]), self._script[1]))
            self._script = None
        if tag == "style" and self._style is not None:
            self.styles.append(("".join(self._style[0]), self._style[1]))
            self._style = None
        if tag == "h2" and self._h2 is not None:
            self.h2.append((" ".join("".join(self._h2[0]).split()), self._h2[1], self._h2[2]))
            self._h2 = None
        if tag in VOID:
            return
        if not self.stack:
            self.structure_errors.append((line, f"</{tag}> closes nothing"))
            return
        if self.stack[-1][0] == tag:
            self.stack.pop()
            return
        names = [t for t, _ in self.stack]
        if tag in names:
            idx = len(names) - 1 - names[::-1].index(tag)
            skipped = self.stack[idx + 1:]
            bad = [(t, ln) for t, ln in skipped if t not in OPTIONAL_CLOSE]
            for t, ln in bad:
                self.structure_errors.append((ln, f"<{t}> opened on line {ln} is not closed before </{tag}> on line {line}"))
            del self.stack[idx:]
        else:
            self.structure_errors.append((line, f"</{tag}> does not match the open <{self.stack[-1][0]}> from line {self.stack[-1][1]}"))

    def handle_data(self, data):
        if self._code is not None:
            self._code[0].append(data)
        if self._script is not None:
            self._script[0].append(data)
        if self._style is not None:
            self._style[0].append(data)
        if self._h2 is not None:
            self._h2[0].append(data)


def find_page(nn: str):
    hits = sorted((REPO / "site" / "modules").glob(f"{nn}-*"))
    hits = [h for h in hits if h.is_dir()]
    return hits[0] if hits else None


# =========================================================================== shell command extraction

PH_OPEN, PH_CLOSE = "\x01", "\x02"
ANGLE_PLACEHOLDER = re.compile(r"<([A-Za-z][\w.:/-]*)>")
KEYWORDS_STRIP = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "time", "exec", "command", "builtin", "nohup"}
KEYWORDS_END = {"done", "fi", "esac", "}", ";;"}
KEYWORDS_DROP = {"for", "case", "select", "function"}


@dataclass
class Word:
    value: str = ""
    placeholder: bool = False
    vars: list = field(default_factory=list)
    raw: str = ""
    unquoted: str = ""      # the characters of the word that were outside any quotes
    subst: list = field(default_factory=list)   # commands inside $( … ) in this word

    def zsh_expands(self):
        """Why zsh would not pass this word through unchanged, or None."""
        if re.search(r"[*?\[\]]", self.unquoted):
            return "unquoted [ ] * or ? is a glob pattern in zsh (\"no matches found\"): quote the word"
        if re.search(r"\{[^{}]*,[^{}]*\}", self.unquoted):
            return "unquoted {a,b} is brace expansion in zsh and splits into several words: quote the word"
        return None


@dataclass
class Command:
    argv: list            # strings, placeholders substituted
    words: list           # Word objects
    line: int             # 0-based line within the text
    text: str             # source text of the command

    @property
    def placeholders(self):
        return [w for w in self.words if w.placeholder]


class ShellParser:
    """A small, forgiving parser for the bash a lab page shows.

    It understands quoting, backslash-newline continuations, comments, `$( … )` and
    backticks (whose commands are extracted too), `${…}`/`$VAR` expansions, `&&`,
    `||`, `;`, `|`, `&`, subshell parentheses, redirections, heredocs (whose bodies
    are skipped), `for … do … done` / `if … then … fi`, and leading `VAR=value`
    assignments. Every expansion becomes a placeholder value, except a variable
    assigned a plain literal earlier in the same text.
    """

    def __init__(self, text: str):
        self.s = ANGLE_PLACEHOLDER.sub(lambda m: f"{PH_OPEN}{m.group(1)}{PH_CLOSE}", text)
        self.n = len(self.s)
        self.i = 0
        self.commands: list[Command] = []
        self.assigned: dict[str, str] = {}
        self.pending_heredocs: list[tuple[str, bool]] = []
        self.assignments: list = []

    def line_at(self, pos: int) -> int:
        return self.s.count("\n", 0, pos)

    def parse(self) -> list[Command]:
        self._sequence(end_paren=False)
        self.commands.sort(key=lambda c: c.line)
        return self.commands

    # -- sequence of commands until EOF or an unmatched ')'
    def _sequence(self, end_paren: bool):
        s = self.s
        words: list[Word] = []
        word: Word | None = None
        start = self.i
        discard_next = False

        def end_word():
            nonlocal word, discard_next
            if word is not None:
                if discard_next:
                    discard_next = False
                else:
                    words.append(word)
            word = None

        def end_cmd(at):
            nonlocal words, start
            end_word()
            if words:
                self._emit(words, start, at)
            words = []

        def ensure_word():
            nonlocal word, start
            if word is None:
                if not words:
                    start = self.i
                word = Word()
            return word

        while self.i < self.n:
            c = s[self.i]
            if c == "\\" and self.i + 1 < self.n and s[self.i + 1] == "\n":
                self.i += 2
                continue
            if c in " \t\r":
                end_word()
                self.i += 1
                continue
            if c == "\n":
                end_cmd(self.i)
                self.i += 1
                self._skip_heredocs()
                start = self.i
                continue
            if c == "#" and word is None:
                while self.i < self.n and s[self.i] != "\n":
                    self.i += 1
                continue
            if c == ")" and end_paren:
                end_cmd(self.i)
                self.i += 1
                return
            if c == "(" and word is None:
                end_cmd(self.i)
                if s.startswith("((", self.i):
                    self.i = self._skip_balanced(self.i + 2, "((", "))")
                    continue
                self.i += 1
                self._sequence(end_paren=True)
                start = self.i
                continue
            if c == "&" and s.startswith("&>", self.i):
                end_word()
                self.i += 2
                if self.i < self.n and s[self.i] == ">":
                    self.i += 1
                discard_next = True
                continue
            if c in ";&|":
                end_cmd(self.i)
                while self.i < self.n and s[self.i] in ";&|":
                    self.i += 1
                start = self.i
                continue
            if c in "<>":
                if word is not None and re.fullmatch(r"\d+", word.value) and not word.placeholder:
                    word = None
                else:
                    end_word()
                if s.startswith("<<", self.i) and not s.startswith("<<<", self.i):
                    self.i += 2
                    strip_tabs = False
                    if self.i < self.n and s[self.i] == "-":
                        strip_tabs = True
                        self.i += 1
                    while self.i < self.n and s[self.i] in " \t":
                        self.i += 1
                    m = re.match(r"""(['"]?)([A-Za-z_][\w-]*)\1""", s[self.i:])
                    if m:
                        self.pending_heredocs.append((m.group(2), strip_tabs))
                        self.i += m.end()
                    continue
                while self.i < self.n and s[self.i] in "<>&|":
                    self.i += 1
                if self.i < self.n and (s[self.i].isdigit() or s[self.i] == "-") and s[self.i - 1] == "&":
                    while self.i < self.n and (s[self.i].isdigit() or s[self.i] == "-"):
                        self.i += 1
                    continue
                discard_next = True
                continue
            # word characters
            w = ensure_word()
            if c == "'":
                j = s.find("'", self.i + 1)
                j = self.n if j < 0 else j
                self._literal(w, s[self.i + 1:j])
                w.raw += s[self.i:j + 1]
                self.i = j + 1
            elif c == '"':
                self._dquote(w)
            elif c == "$":
                self._dollar(w)
            elif c == "`":
                self._backtick(w)
            elif c == PH_OPEN:
                j = s.find(PH_CLOSE, self.i)
                name = s[self.i + 1:j]
                w.value += PLACEHOLDER
                w.placeholder = True
                w.vars.append(f"<{name}>")
                w.raw += f"<{name}>"
                self.i = j + 1
            elif c == "\\" and self.i + 1 < self.n:
                w.value += s[self.i + 1]
                w.raw += s[self.i:self.i + 2]
                self.i += 2
            else:
                w.value += c
                w.raw += c
                w.unquoted += c
                self.i += 1
        end_cmd(self.i)

    def _literal(self, w: Word, text: str):
        # placeholders marked inside quotes
        parts = re.split(f"{PH_OPEN}([^{PH_CLOSE}]*){PH_CLOSE}", text)
        for k, part in enumerate(parts):
            if k % 2:
                w.value += PLACEHOLDER
                w.placeholder = True
                w.vars.append(f"<{part}>")
            else:
                w.value += part

    def _dquote(self, w: Word):
        s = self.s
        w.raw += '"'
        self.i += 1
        while self.i < self.n and s[self.i] != '"':
            c = s[self.i]
            if c == "\\" and self.i + 1 < self.n:
                nxt = s[self.i + 1]
                if nxt == "\n":
                    self.i += 2
                    continue
                if nxt in '"\\$`':
                    w.value += nxt
                else:
                    w.value += c + nxt
                w.raw += c + nxt
                self.i += 2
            elif c == "$":
                self._dollar(w)
            elif c == "`":
                self._backtick(w)
            elif c == PH_OPEN:
                j = s.find(PH_CLOSE, self.i)
                w.value += PLACEHOLDER
                w.placeholder = True
                w.vars.append(f"<{s[self.i + 1:j]}>")
                w.raw += f"<{s[self.i + 1:j]}>"
                self.i = j + 1
            else:
                w.value += c
                w.raw += c
                self.i += 1
        w.raw += '"'
        self.i += 1

    def _skip_balanced(self, i, open_, close):
        depth = 1
        while i < self.n and depth:
            if self.s.startswith(close, i):
                depth -= 1
                i += len(close)
            elif self.s.startswith(open_, i):
                depth += 1
                i += len(open_)
            else:
                i += 1
        return i

    def _dollar(self, w: Word):
        s, i = self.s, self.i
        begin = i
        if s.startswith("$((", i):
            self.i = self._skip_balanced(i + 3, "((", "))")
            w.value += "0"
            w.placeholder = True
            w.vars.append("$((…))")
        elif s.startswith("$(", i):
            self.i = i + 2
            before = len(self.commands)
            self._sequence(end_paren=True)
            w.subst.extend(self.commands[before:])
            w.value += PLACEHOLDER
            w.placeholder = True
            w.vars.append("$(…)")
        elif s.startswith("${", i):
            j = s.find("}", i)
            j = self.n if j < 0 else j
            inner = s[i + 2:j]
            name = re.match(r"[#!=]?([A-Za-z_]\w*|\d+|[@*?$!#-])?", inner).group(1) or "?"
            if inner.startswith("=") or re.search(r"\[[@*]\]", inner):
                w.value += PLACEHOLDER          # ${=VAR} / ${ids[@]}: zsh splits these into words
                w.placeholder = True
                w.vars.append("@" + name)
            else:
                self._var(w, name)
            self.i = j + 1
        elif s.startswith("$'", i):
            j = s.find("'", i + 2)
            j = self.n if j < 0 else j
            w.value += s[i + 2:j]
            self.i = j + 1
        else:
            m = re.match(r"\$([A-Za-z_]\w*|\d|[@*?$!#-])", s[i:])
            if m:
                self._var(w, m.group(1))
                self.i = i + m.end()
            else:
                w.value += "$"
                self.i = i + 1
        w.raw += s[begin:self.i]

    def _var(self, w: Word, name: str):
        if name in self.assigned:
            w.value += self.assigned[name]
        else:
            w.value += PLACEHOLDER
            w.placeholder = True
        w.vars.append("$" + name)

    def _backtick(self, w: Word):
        j = self.s.find("`", self.i + 1)
        j = self.n if j < 0 else j
        inner = ShellParser(self.s[self.i + 1:j])
        base = self.line_at(self.i)
        for cmd in inner.parse():
            cmd.line += base
            self.commands.append(cmd)
        w.value += PLACEHOLDER
        w.placeholder = True
        w.vars.append("`…`")
        w.raw += self.s[self.i:j + 1]
        self.i = j + 1

    def _skip_heredocs(self):
        while self.pending_heredocs:
            delim, strip_tabs = self.pending_heredocs.pop(0)
            while self.i < self.n:
                j = self.s.find("\n", self.i)
                j = self.n if j < 0 else j
                line = self.s[self.i:j]
                self.i = min(j + 1, self.n)
                if (line.lstrip("\t") if strip_tabs else line).strip() == delim:
                    break

    def _emit(self, words: list, start: int, end: int):
        # strip shell keywords and leading assignments
        while words:
            first = words[0]
            if not first.placeholder and first.raw in KEYWORDS_END:
                words = words[1:]
                continue
            if not first.placeholder and first.raw in KEYWORDS_DROP:
                return
            if not first.placeholder and first.raw in KEYWORDS_STRIP:
                words = words[1:]
                continue
            m = re.match(r"([A-Za-z_]\w*)=", first.raw)
            if m:
                name = m.group(1)
                self._record_assignment(name, first, start)
                value = first.value[len(name) + 1:]
                if first.placeholder:
                    self.assigned.pop(name, None)
                else:
                    self.assigned[name] = value
                words = words[1:]
                continue
            break
        if not words:
            return
        if words[0].raw in ("export", "local", "typeset", "declare", "readonly"):
            for w in words[1:]:
                m = re.match(r"([A-Za-z_]\w*)=", w.raw)
                if m:
                    self._record_assignment(m.group(1), w, start)
        text = self.s[start:end].strip()
        text = re.sub(f"{PH_OPEN}([^{PH_CLOSE}]*){PH_CLOSE}", r"<\1>", text)
        self.commands.append(Command([w.value for w in words], words, self.line_at(start), text))


    def _record_assignment(self, name, word, start):
        self.assignments.append(Assignment(name, self.line_at(start), bool(re.match(r"[A-Za-z_]\w*=\(", word.raw)),
                                           list(word.subst), word.raw))


@dataclass
class Assignment:
    name: str
    line: int             # 0-based line within the text
    array: bool           # NAME=( … ): a zsh array
    cmds: list            # commands inside $( … ) on the right-hand side
    raw: str


def extract_commands(text: str) -> list[Command]:
    return ShellParser(text).parse()


def extract_all(text: str):
    """(commands, assignments) of a bash text."""
    p = ShellParser(text)
    return p.parse(), p.assignments


def is_aws(cmd: Command) -> bool:
    return bool(cmd.argv) and cmd.argv[0] == "aws"


# =========================================================================== the AWS CLI rule and parse check

AWS_EXEMPT_PROFILE = {("sso", "login"), ("configure", None)}
GLOBAL_WITH_VALUE = {"--profile", "--region", "--output", "--query", "--endpoint-url", "--cli-read-timeout",
                     "--cli-connect-timeout", "--color", "--ca-bundle", "--cli-binary-format", "--cli-auto-prompt"}


def aws_service_op(argv: list):
    """(service, operation) of `aws …`, skipping global options before the service."""
    rest, k = [], 1
    while k < len(argv):
        a = argv[k]
        if a.startswith("--"):
            if a.split("=")[0] in GLOBAL_WITH_VALUE and "=" not in a:
                k += 2
            else:
                k += 1
            if not rest:
                continue
            break
        rest.append(a)
        k += 1
        if len(rest) == 2:
            break
    svc = rest[0] if rest else None
    op = rest[1] if len(rest) > 1 else None
    return svc, op


def option_value(argv: list, name: str):
    for k, a in enumerate(argv):
        if a == name and k + 1 < len(argv):
            return argv[k + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def profile_problem(cmd: Command):
    """None when the profile rule holds, else a message. Returns ('ok', profile) style tuple."""
    svc, op = aws_service_op(cmd.argv)
    if (svc, op) in AWS_EXEMPT_PROFILE or (svc, None) in AWS_EXEMPT_PROFILE:
        return None, None
    prof = option_value(cmd.argv, "--profile")
    if prof is None:
        return "bare `aws` command: name the account with --profile sandbox (or --profile default for a management-account step)", None
    word = next((cmd.words[k + 1] for k, a in enumerate(cmd.argv) if a == "--profile" and k + 1 < len(cmd.words)), None)
    if word is not None and word.placeholder:
        return f"--profile comes from a variable ({', '.join(word.vars)}); write --profile sandbox or --profile default", None
    if prof not in ("sandbox", "default", "sandbox-breakglass"):
        return f"--profile {prof}: the contract allows only sandbox, default or sandbox-breakglass", prof
    return None, prof


# Runs inside the AWS CLI's own interpreter. Reads a JSON list of jobs on stdin and
# writes a JSON list of results. For each job it builds a fresh CLI driver and runs the
# command exactly as `aws` would, except that (1) sockets cannot connect, (2) a
# 'before-call' hook, which botocore fires after the CLI parsed the arguments, unpacked
# shorthand and file:// values and validated the parameters against the service model,
# records that the command got that far and aborts it, and (3) 'before-send' aborts too.
CLI_HELPER = r'''
import io, json, os, signal, socket, sys, contextlib
def _no_net(*a, **k):
    raise OSError("courtside check: network disabled")
socket.socket.connect = _no_net
socket.socket.connect_ex = _no_net
socket.create_connection = _no_net
socket.getaddrinfo = _no_net
import awscli.clidriver as cd

class Reached(Exception):
    pass

class Timeout(BaseException):
    pass

def _alarm(*a):
    raise Timeout()

def lookup(driver, argv):
    try:
        table = driver._get_command_table()
        words = [a for a in argv if not a.startswith("-")]
        cmd = table.get(words[0]) if words else None
        if cmd is None:
            return None
        sub = cmd.subcommand_table if hasattr(cmd, "subcommand_table") else cmd._get_command_table()
        op = sub.get(words[1]) if len(words) > 1 else None
        model = getattr(op, "_operation_model", None)
        if model is None:
            return {"kind": "custom"}
        return {"kind": "api", "service": model.service_model.service_name, "operation": model.name}
    except Exception as exc:
        return {"kind": "unknown", "error": str(exc)}

def one(argv):
    # `aws configure set` writes to the config file: restore it so every job starts the same.
    with open(os.environ["AWS_CONFIG_FILE"], "w") as f:
        f.write(os.environ["COURTSIDE_CLI_CONFIG"])
    state = {"reached": None}
    def before_call(model=None, params=None, **kw):
        state["reached"] = "%s.%s" % (model.service_model.service_name, model.name)
        raise Reached("stopped before sending " + state["reached"])
    def before_send(**kw):
        raise Reached("stopped at before-send")
    out, err = io.StringIO(), io.StringIO()
    rc = None
    info = None
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(20)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            driver = cd.create_clidriver(argv)
            driver.session.register("before-call", before_call)
            driver.session.register("before-send", before_send)
            info = lookup(driver, argv)
            rc = cd.AWSCLIEntryPoint(driver).main(argv)
    except Timeout:
        rc = 124
        err.write("timed out after 20s")
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else 2
    except BaseException as exc:
        rc = 255
        err.write("%s: %s" % (type(exc).__name__, exc))
    finally:
        signal.alarm(0)
    return {"rc": rc, "reached": state["reached"], "stdout": out.getvalue()[-2000:],
            "stderr": err.getvalue()[-3000:], "info": info}

jobs = json.load(sys.stdin)
results = [one(j) for j in jobs]
sys.__stdout__.write(json.dumps(results))
'''

# default and sandbox carry dummy static keys (an explicit --profile ignores the
# environment's keys); `aws sso login` is pointed at the separate SSO profile.
CLI_CONFIG = """[default]
region = us-west-2
aws_access_key_id = AKIAIOSFODNN7EXAMPLE
aws_secret_access_key = courtside-offline-check-not-a-real-key
[profile sandbox]
region = us-west-2
aws_access_key_id = AKIAIOSFODNN7EXAMPLE
aws_secret_access_key = courtside-offline-check-not-a-real-key
[profile courtside-sso-check]
region = us-west-2
sso_session = personal
sso_account_id = 222222222222
sso_role_name = AdministratorAccess
[sso-session personal]
sso_start_url = https://courtside-check.invalid/start
sso_region = us-west-2
sso_registration_scopes = sso:account:access
"""

PARSE_ERROR = re.compile(
    r"Unknown options|invalid choice|Found invalid choice|the following arguments are required|ParamValidation|"
    r"Parameter validation failed|Error parsing parameter|expected one argument|argument [-\w]+:|"
    r"Invalid choice|is not a valid|invalid literal|Expected:|Invalid JSON|Bad value for", re.I)
# `aws login` opens a browser before it makes any network call, so it is never run through the parser.
INTERACTIVE = {("configure", None), ("configure", "sso"), ("configure", "sso-session"), ("login", None)}


def aws_cli_python():
    exe = shutil.which("aws")
    if not exe:
        return None, None
    try:
        first = Path(exe).resolve().read_text(errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return None, None
    if not first.startswith("#!"):
        return None, None
    py = first[2:].strip().split()[0]
    rc, out, err = run(["aws", "--version"], timeout=20)
    return (py if Path(py).exists() else None), (out or err).strip()


def _cache_key(argv, version):
    files = []
    for a in argv:
        m = re.match(r"(?:file|fileb)://(.+)", a)
        if m:
            p = Path(m.group(1)) if os.path.isabs(m.group(1)) else REPO / m.group(1)
            try:
                st = p.stat()
                files.append([str(p), st.st_mtime_ns, st.st_size])
            except OSError:
                files.append([str(p), None])
    blob = json.dumps([HELPER_VERSION, CLI_HELPER, CLI_CONFIG, version, argv, files])
    return hashlib.sha256(blob.encode()).hexdigest()


def cli_parse(argvs: list, workers: int = 4) -> list:
    """Run each argv (without the leading 'aws') through the real CLI parser. Cached."""
    py, version = aws_cli_python()
    if py is None:
        return [{"rc": None, "stderr": "AWS CLI v2 not found (aws on PATH)", "reached": None, "info": None}] * len(argvs)
    cache = WORK / "cli-cache"
    results: list = [None] * len(argvs)
    todo = []
    for k, argv in enumerate(argvs):
        key = _cache_key(argv, version)
        f = cache / key[:2] / (key + ".json")
        if f.exists():
            try:
                results[k] = json.loads(f.read_text())
                results[k]["cached"] = True
                continue
            except (OSError, ValueError):
                pass
        todo.append((k, argv, f))
    if todo:
        helper = WORK / f"cli_helper_v{HELPER_VERSION}_{hashlib.sha256(CLI_HELPER.encode()).hexdigest()[:10]}.py"
        if not helper.exists():
            atomic_write(helper, CLI_HELPER)
        chunks = [todo[k::workers] for k in range(min(workers, len(todo)))]

        def run_chunk(chunk):
            WORK.mkdir(parents=True, exist_ok=True)
            home = Path(tempfile.mkdtemp(prefix="cli-home-", dir=WORK))
            try:
                (home / ".aws").mkdir()
                cfg = home / ".aws" / "config"
                cfg.write_text(CLI_CONFIG)
                env = safe_env({
                    "AWS_CONFIG_FILE": str(cfg),
                    "COURTSIDE_CLI_CONFIG": CLI_CONFIG,
                    "AWS_SHARED_CREDENTIALS_FILE": str(home / ".aws" / "credentials"),
                    "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
                    "AWS_SECRET_ACCESS_KEY": "courtside-offline-check-not-a-real-key",
                    "AWS_EC2_METADATA_DISABLED": "true",
                    "AWS_PAGER": "",
                    "AWS_CLI_AUTO_PROMPT": "off",
                    "AWS_MAX_ATTEMPTS": "1",
                }, home=home)
                jobs = [a + ["--endpoint-url", BLACKHOLE] if not _has(a, "--endpoint-url") else a for _, a, _ in chunk]
                rc, out, err = run([py, "-I", str(helper)], cwd=REPO, env=env,
                                   stdin_text=json.dumps(jobs), timeout=30 + 25 * len(chunk))
                try:
                    res = json.loads(out)
                except ValueError:
                    res = [{"rc": None, "stderr": f"CLI helper failed (exit {rc}): {err[-500:]}", "reached": None, "info": None}] * len(chunk)
                return res
            finally:
                shutil.rmtree(home, ignore_errors=True)

        with futures.ThreadPoolExecutor(max_workers=len(chunks)) as pool:
            for chunk, res in zip(chunks, pool.map(run_chunk, chunks)):
                for (k, argv, f), r in zip(chunk, res):
                    results[k] = r
                    if r.get("rc") is not None and r.get("rc") != 124:
                        atomic_write(f, json.dumps(r))
    return results


def _has(argv, opt):
    return any(a == opt or a.startswith(opt + "=") for a in argv)


def for_parse(cmd: Command) -> list:
    """argv to give the CLI parser: profiles normalised to ones the isolated config has."""
    argv = list(cmd.argv[1:])
    sso_login = aws_service_op(cmd.argv) == ("sso", "login")
    for k, a in enumerate(argv):
        if a == "--profile" and k + 1 < len(argv) and (sso_login or argv[k + 1] not in ("sandbox", "default", "sandbox-breakglass")):
            argv[k + 1] = "courtside-sso-check" if sso_login else "sandbox"
    if sso_login and not _has(argv, "--profile") and not _has(argv, "--sso-session"):
        argv += ["--profile", "courtside-sso-check"]
    return argv


def classify_cli(cmd: Command, res: dict):
    """('ok'|'fail'|'warn', message)."""
    svc, op = aws_service_op(cmd.argv)
    if res.get("reached"):
        return "ok", f"parsed and validated; stopped before sending {res['reached']}"
    rc = res.get("rc")
    err = (res.get("stderr") or "").strip()
    msg = _cli_error_text(err)
    if rc == 0:
        return "ok", "parsed; finished without an API call"
    if "courtside check: network disabled" in err:
        return "ok", "parsed; stopped when it tried to open a network connection"
    if rc is None:
        return "warn", msg or "could not run the AWS CLI"
    if rc == 124:
        return "warn", "the CLI did not stop within 20s; could not check this command"
    if PLACEHOLDER in err or "courtside-placeholder" in err:
        names = ", ".join(sorted({v for w in cmd.placeholders for v in w.vars})) or "a placeholder"
        return "warn", f"could not check a value that comes from {names}: {msg}"
    if "Unable to load paramfile" in err:
        return "warn", f"{msg} (a file the learner creates earlier is fine; a repo file is checked under references)"
    if PARSE_ERROR.search(err):
        return "fail", msg
    return "warn", f"the CLI stopped before making a request, for a reason that is not a parse error: {msg}"


def _cli_error_text(err: str) -> str:
    lines = [l.strip() for l in err.splitlines() if l.strip()]
    keep = [l for l in lines if not re.match(r"(usage:|To see help text|aws help|aws <command>|\[options\])", l)]
    text = " ".join(keep)
    text = text.replace("aws: [ERROR]: ", "").replace("An error occurred (ParamValidation): ", "")
    return _clip(text, 300)


# =========================================================================== JMESPath

@dataclass
class QueryProblem:
    certain: bool
    message: str


def check_query(expr: str, service: str | None = None, operation: str | None = None):
    """Compile with jmespath; then, if the output shape is known, check field names."""
    import jmespath
    from jmespath import exceptions as jex

    try:
        ast_ = jmespath.compile(expr).parsed
    except jex.JMESPathError as exc:
        return [QueryProblem(True, f"--query does not compile: {' '.join(str(exc).split())}")]
    if not service or not operation:
        return []
    shape = _output_shape(service, operation)
    if shape is None:
        return []
    problems: list[QueryProblem] = []
    _walk(ast_, shape, problems)
    return problems


def _output_shape(service, operation):
    try:
        import botocore.session

        sess = _output_shape.__dict__.setdefault("session", botocore.session.get_session())
        model = sess.get_service_model(service).operation_model(operation)
    except Exception:
        return None
    shape = model.output_shape
    if shape is None or shape.type_name != "structure":
        return None
    if any(m.serialization.get("eventstream") or getattr(m, "type_name", "") == "blob" and m.serialization.get("payload")
           for m in shape.members.values()):
        return None
    if shape.serialization.get("payload") or model.has_event_stream_output:
        return None
    return shape


class _ListOf:
    """The list a projection produces, so that a later flatten or projection can see its elements."""
    type_name = "list"
    name = "list"

    def __init__(self, member):
        self.member = member


def _list_of(shape):
    return _ListOf(shape) if shape is not None else None


# Shape kinds tracked while walking: a botocore shape, _ListOf, or None (unknown).
def _walk(node, shape, problems):
    """Return the shape the node evaluates to, given the current shape (None = unknown)."""
    t = node["type"]
    ch = node.get("children", [])
    if t == "field":
        if shape is None:
            return None
        if shape.type_name == "structure":
            name = node["value"]
            if name in shape.members:
                return shape.members[name]
            close = [m for m in shape.members if m.lower() == name.lower()]
            hint = f"; did you mean {close[0]}?" if close else ""
            members = ", ".join(sorted(shape.members)[:12])
            problems.append(QueryProblem(True, f"--query: {shape.name} has no field {name!r}{hint} (fields: {members})"))
            return None
        if shape.type_name == "map":
            return shape.value
        if shape.type_name == "list":
            return None  # a field of a list is null in JMESPath, not an error worth guessing about
        return None
    if t == "subexpression":
        cur = shape
        for c in ch:
            cur = _walk(c, cur, problems)
        return cur
    if t == "index_expression":
        cur = shape
        for c in ch:
            cur = _walk(c, cur, problems)
        return cur
    if t in ("index",):
        return shape.member if shape is not None and shape.type_name == "list" else None
    if t == "slice":
        return shape
    if t == "projection":
        left = _walk(ch[0], shape, problems)
        elem = left.member if left is not None and left.type_name == "list" else None
        return _list_of(_walk(ch[1], elem, problems))
    if t == "value_projection":
        left = _walk(ch[0], shape, problems)
        elem = None
        if left is not None and left.type_name == "map":
            elem = left.value
        return _list_of(_walk(ch[1], elem, problems))
    if t == "filter_projection":
        left = _walk(ch[0], shape, problems)
        elem = left.member if left is not None and left.type_name == "list" else None
        _walk(ch[2], elem, problems)  # condition
        return _list_of(_walk(ch[1], elem, problems))
    if t == "flatten":
        inner = _walk(ch[0], shape, problems)
        if inner is not None and inner.type_name == "list":
            m = inner.member
            return _ListOf(m.member) if m is not None and m.type_name == "list" else inner
        return None
    if t == "pipe":
        left = _walk(ch[0], shape, problems)
        _walk(ch[1], left, problems)
        return None
    if t in ("multi_select_list",):
        for c in ch:
            _walk(c, shape, problems)
        return None
    if t == "multi_select_dict":
        for c in ch:
            _walk(c, shape, problems)
        return None
    if t == "key_val_pair":
        for c in ch:
            _walk(c, shape, problems)
        return None
    if t in ("comparator", "and_expression", "or_expression", "not_expression"):
        for c in ch:
            _walk(c, shape, problems)
        return None
    if t == "function_expression":
        for c in ch:
            _walk(c, shape, problems)
        return None
    if t == "expref":
        # &expr is evaluated against elements of whatever list it is applied to: unknown here
        return None
    if t == "current":
        return shape
    return None


# =========================================================================== individual checks

class Lab:
    def __init__(self, nn: str, page: Path | None = None):
        self.nn = nn
        self.labid = f"lab{nn}"
        self.module_dir = find_page(nn)
        self.slug = self.module_dir.name if self.module_dir else None
        self.page = self.module_dir / "lab.html" if self.module_dir else None
        if page is not None:
            self.page = Path(page).resolve()
        self.page_text = self.page.read_text(encoding="utf-8") if self.page and self.page.exists() else None
        self.parser = None
        self.commands: list[tuple[Command, CodeBlock]] = []
        self.inline_commands: list[tuple[Command, CodeBlock]] = []
        if self.page_text is not None:
            p = PageParser()
            try:
                p.feed(self.page_text)
                p.close()
            except Exception as exc:  # html.parser is forgiving; this is a last resort
                p.structure_errors.append((0, f"HTML parser gave up: {exc}"))
            self.parser = p
            for b in p.blocks:
                if not b.inline and b.lang in ("bash", "sh", "zsh", "shell", "console"):
                    for c in extract_commands(b.text):
                        self.commands.append((c, b))
                elif b.inline and re.match(r"\s*\(?\s*(aws|python3?|\.venv/bin/python|npx|cd|eval)\b", b.text):
                    for c in extract_commands(b.text):
                        self.inline_commands.append((c, b))
        self.manifest = None
        self.manifest_error = None
        self.full_manifest = None
        self.full_manifest_error = None
        self.strict = False
        self.full_synth_error = None
        self.synth_dirs: dict[str, Path] = {}
        self.synth_ok = False

    def where(self, block: CodeBlock, cmd: Command | None = None) -> str:
        line = block.line + (cmd.line if cmd else 0)
        return f"{rel(self.page)}:{line}"

    def all_commands(self):
        return self.commands + self.inline_commands

    def load_full_manifest(self):
        """Every lab's stacks (no COURTSIDE_LABS filter), for stacks a page borrows from another lab."""
        if self.full_manifest is not None or self.full_manifest_error is not None:
            return self.full_manifest
        if not (INFRA / "scripts" / "manifest.ts").exists():
            self.full_manifest_error = "infra/scripts/manifest.ts does not exist yet"
            return None
        rc, out, err = run([*npx("tsx"), "scripts/manifest.ts"], cwd=INFRA, timeout=300,
                           env=safe_env({"AWS_ENDPOINT_URL": BLACKHOLE}, home=_tmp_home()))
        try:
            self.full_manifest = json.loads(out) if rc == 0 else None
        except ValueError:
            self.full_manifest = None
        if self.full_manifest is None:
            self.full_manifest_error = f"manifest.ts for all labs failed (exit {rc}): {_tail(err or out)}"
        return self.full_manifest

    # -- manifest
    def load_manifest(self):
        if self.manifest is not None or self.manifest_error is not None:
            return self.manifest
        script = INFRA / "scripts" / "manifest.ts"
        if not script.exists():
            self.manifest_error = "infra/scripts/manifest.ts does not exist yet (the CDK foundation agent writes it)"
            return None
        rc, out, err = run([*npx("tsx"), "scripts/manifest.ts"], cwd=INFRA, timeout=180,
                           env=safe_env({"COURTSIDE_LABS": self.labid, "AWS_ENDPOINT_URL": BLACKHOLE}, home=_tmp_home()))
        if rc != 0:
            self.manifest_error = f"manifest.ts failed (exit {rc}): {_tail(err)}"
            return None
        try:
            data = json.loads(out)
        except ValueError:
            self.manifest_error = f"manifest.ts did not print JSON: {_clip(out, 200)}"
            return None
        entry = data.get(self.labid)
        if entry is None:
            self.manifest_error = f"manifest has no entry for {self.labid} (is there an infra/lib/{self.labid}/register.ts?)"
            return None
        self.manifest = entry
        return entry


def npx(tool: str) -> list:
    """The infra package's own binary (what `npx <tool>` resolves to), without npx's start-up and registry lookups."""
    local = INFRA / "node_modules" / ".bin" / tool
    return [str(local)] if local.exists() else ["npx", tool]


def _tmp_home() -> Path:
    h = WORK / "home"
    h.mkdir(parents=True, exist_ok=True)
    return h


def _tail(text: str, n: int = 6) -> str:
    """The useful end of tool output: the first 'Error:' line if there is one, else the last lines."""
    lines = [l for l in text.strip().splitlines() if l.strip() and not l.lstrip().startswith("at ")
             and not l.startswith("Node.js v")]
    errs = [l.strip() for l in lines if re.match(r"\s*(\w*Error|error TS\d+|\[Error)", l)]
    if errs:
        return " | ".join(dict.fromkeys(errs[:3]))[-600:]
    return " | ".join(lines[-n:])[-600:]


HEX = re.compile(r"(?<![\w&])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")


def contract_callout() -> str | None:
    doc = REPO / "docs" / "lab-contract.md"
    try:
        text = doc.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'(<div class="callout trap"><span class="label">Not yet run end to end</span>.*?</div>)', text, re.S)
    return m.group(1) if m else None



def _norm_html(s: str) -> str:
    s = re.sub(r">\s+<", "><", s)
    return " ".join(s.split())


def check_page(lab: Lab) -> Result:
    r = Result("page")
    if lab.page is None or lab.page_text is None:
        r.fail("", f"site/modules/{lab.nn}-*/lab.html", "no lab page for this lab number")
        return r
    path = rel(lab.page)
    text = lab.page_text
    p = lab.parser
    n = 0

    def ok(what):
        nonlocal n
        n += 1
        r.checked.append(what)

    if re.search(r'<span class="label">\s*Plan only\s*</span>', text) or "Lab plan" in text[:3000]:
        r.fail(path, "Plan only", "this page is still the 'Plan only' design sketch: the lab has not been written yet")
    ok("not a plan sketch")
    if not text.rstrip().endswith("</html>"):
        r.fail(f"{path}:{text.count(chr(10)) + 1}", text.rstrip()[-40:], "the page does not end with </html> (truncated?)")
    ok("ends with </html>")
    for line, msg in p.structure_errors[:20]:
        r.fail(f"{path}:{line}", "", f"malformed HTML: {msg}")
    for tag, line in [s for s in p.stack if s[0] not in OPTIONAL_CLOSE | {"html", "body", "head"}][:10]:
        r.fail(f"{path}:{line}", f"<{tag}>", "element is never closed")
    ok("HTML structure")
    body = p.body_attrs
    if body.get("data-page") != "lab":
        r.fail(path, f'data-page="{body.get("data-page")}"', 'the <body> must have data-page="lab"')
    want_module = f"m{lab.nn}"
    if body.get("data-module") != want_module:
        r.fail(path, f'data-module="{body.get("data-module")}"', f'the <body> must have data-module="{want_module}"')
    ok("body data-page and data-module")
    # hex colours
    lines = text.splitlines()
    places = [(css, ln) for css, ln in p.styles] + [(st, ln) for st, ln in p.style_attrs] + [(v, ln) for _, v, ln in p.colour_attrs]
    for css, base in places:
        for m in HEX.finditer(css):
            line = base + css.count("\n", 0, m.start())
            r.fail(f"{path}:{line}", m.group(0), "hard-coded hex colour: use a CSS variable from site/assets/styles.css")
    ok("no hex colours")
    for tag, attr, url, line in p.srcs:
        if re.match(r"(?i)^(https?:)?//", url.strip()):
            r.fail(f"{path}:{line}", f'<{tag} {attr}="{url}">', "external resource: pages must work offline from file://")
    ok("no external resources")
    seen = {}
    for sid, line in p.steps:
        if not sid:
            r.fail(f"{path}:{line}", '<li class="step">', "step has no id")
            continue
        if sid in seen:
            r.fail(f"{path}:{line}", sid, f"duplicate step id (first used on line {seen[sid]})")
        seen.setdefault(sid, line)
        if not re.fullmatch(r"[px]\d+-s\d+", sid):
            r.warn(f"{path}:{line}", sid, "step ids should look like p<part>-s<step> (stretch: x<part>-s<step>)")
    for ident, lns in p.ids.items():
        if len(lns) > 1 and ident not in seen:
            r.fail(f"{path}:{lns[1]}", f'id="{ident}"', f"duplicate id (also on line {lns[0]})")
    ok("unique step ids")
    for tag, url, line in p.hrefs:
        if url.startswith("#") and len(url) > 1 and url[1:] not in p.ids:
            r.fail(f"{path}:{line}", f'href="{url}"', "in-page link to an id that does not exist")
    ok("in-page links resolve")
    callout = contract_callout()
    if lab.nn in NO_STACK_LABS:
        pass  # the callout describes checks of stacks, tools and aws commands; a lab with no stack has none of them
    elif lab.nn in RUN_LABS:
        if "Not yet run end to end" in text:
            ln = next((k + 1 for k, l in enumerate(lines) if "Not yet run end to end" in l), 0)
            r.fail(f"{path}:{ln}", "Not yet run end to end", "this lab is in RUN_LABS (run on a real account): use the Verified callout instead")
        elif _norm_html(RUN_CALLOUT) not in _norm_html(text):
            r.fail(path, "", "a lab in RUN_LABS needs the Verified callout from docs/lab-contract.md section 8, word for word")
    elif callout is None:
        r.warn("docs/lab-contract.md", "", "could not find the verification callout in the contract; skipped that check")
    elif _norm_html(callout) not in _norm_html(text):
        if "Not yet run end to end" in text:
            ln = next((k + 1 for k, l in enumerate(lines) if "Not yet run end to end" in l), 0)
            r.fail(f"{path}:{ln}", "Not yet run end to end", "the verification callout is not word for word the one in docs/lab-contract.md section 8")
        else:
            r.fail(path, "", "the verification callout from docs/lab-contract.md section 8 is missing")
    ok("verification callout")
    # wrap-up part (section 8, item 6)
    h2 = p.h2
    wrap = [(t, ln) for t, ln, _ in h2 if re.search(r"wrap[\s-]*up", t, re.I)]
    if not wrap:
        old = [(t, ln) for t, ln, _ in h2 if re.search(r"tear\s*-?down", t, re.I)]
        hint = f" (found {old[-1][0]!r}: the last part is now called Wrap up)" if old else ""
        r.fail(path, "", "no wrap-up part: the last lab part needs an <h2> that says \"Wrap up\"" + hint)
    else:
        t, ln = wrap[-1]
        nxt = [l2 for _, l2, _ in h2 if l2 > ln]
        end = nxt[0] if nxt else len(lines) + 1
        in_wrap = [c for c, b in lab.all_commands() if ln <= b.line + c.line < end]
        if not any(_is_tool(c, "courtside.py", "status") for c in in_wrap):
            r.fail(f"{path}:{ln}", t, "the wrap-up part does not run `python tools/courtside.py status`")
        if lab.nn not in NO_STACK_LABS and not any(_is_tool(c, f"{lab.labid}.py", "check", "all") for c in in_wrap):
            r.fail(f"{path}:{ln}", t, f"the wrap-up part does not prove the platform healthy with `python tools/{lab.labid}.py check all`")
        if nxt:
            r.warn(f"{path}:{nxt[0]}", "", "the wrap-up is not the last <h2> part (fine if what follows is not a lab part)")
    ok("wrap-up part")
    # Part 0 readiness (labs 01 and later)
    if lab.nn != "00":
        readies = [(c, b) for c, b in lab.all_commands() if _is_tool(c, "courtside.py", "ready")]
        good = [c for c, b in readies if c.argv[3:4] == [lab.nn] or c.argv[3:4] == [str(int(lab.nn))]]
        for c, b in readies:
            if c not in good:
                r.fail(lab.where(b, c), c.text, f"`courtside.py ready` must name this lab: `python tools/courtside.py ready {lab.nn}`")
        if not readies:
            r.fail(path, "", f"Part 0 does not run `python tools/courtside.py ready {lab.nn}`")
        ok("Part 0 runs courtside.py ready")
    # inline scripts
    WORK.mkdir(parents=True, exist_ok=True)
    tmpdir = Path(tempfile.mkdtemp(prefix="scripts-", dir=WORK))
    try:
        for k, (js, line) in enumerate(p.scripts):
            if not js.strip():
                continue
            f = tmpdir / f"s{k}.js"
            f.write_text(js)
            rc, out, err = run(["node", "--check", str(f)], timeout=30)
            if rc != 0:
                m = re.search(rf"{re.escape(str(f))}:(\d+)", err)
                at = line + (int(m.group(1)) - 1 if m else 0)
                msg = next((l for l in err.splitlines() if re.match(r"\w*Error", l)), _tail(err, 2))
                r.fail(f"{path}:{at}", "<script>", f"node --check: {msg}")
            ok(f"script at line {line}")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    r.count = n
    r.info.append(f"page size {len(text.encode()):,} bytes, {len(p.steps)} steps, {len(lab.commands)} shell commands in bash blocks")
    return r


REPO_PATH = re.compile(r"(?:(?<=file://)|(?<=fileb://)|(?<![\w/.~$-]))((?:infra|src|tools|tests|org)/[\w./@-]*[\w/-])")
GENERATED_PATHS = {"infra/lab.config.json", "infra/cdk.out", "infra/node_modules", "infra/cdk.context.json"}
CDK_VALUE_OPTS = {"-c", "--context", "--profile", "-a", "--app", "-o", "--output", "--require-approval", "-O",
                  "--outputs-file", "--parameters", "-t", "--tags", "--toolkit-stack-name", "-r", "--role-arn",
                  "-m", "--method", "--change-set-name", "--concurrency", "--progress", "--notification-arns",
                  "-b", "--build-exclude", "--plugin", "-e", "--exclusively-not", "--region", "--asset-parallelism"}


def cdk_invocations(lab: Lab):
    """(verb, stacks, contexts, cmd, block) for each `cdk …` command on the page."""
    out = []
    for cmd, block in lab.all_commands():
        argv = cmd.argv
        k = 0
        if argv[:1] == ["npx"]:
            k = 1
        if len(argv) <= k + 1 or argv[k] != "cdk":
            continue
        verb = argv[k + 1]
        stacks, contexts = [], []
        j = k + 2
        while j < len(argv):
            a = argv[j]
            if a in ("-c", "--context") and j + 1 < len(argv):
                contexts.append((argv[j + 1], cmd.words[j + 1]))
                j += 2
                continue
            if a.startswith("--context="):
                contexts.append((a.split("=", 1)[1], cmd.words[j]))
            elif a in CDK_VALUE_OPTS:
                j += 2
                continue
            elif not a.startswith("-"):
                stacks.append((a, cmd.words[j]))
            j += 1
        out.append((verb, stacks, contexts, cmd, block))
    return out


def tool_invocations(lab: Lab):
    """(script, args, cmd, block) for `python tools/X.py …`."""
    out = []
    for cmd, block in lab.all_commands():
        argv = cmd.argv
        if not argv or not re.fullmatch(r"(?:\S*/)?python3?(?:\.\d+)?", argv[0]):
            continue
        if len(argv) < 2 or not re.fullmatch(r"(?:\./)?tools/[\w-]+\.py", argv[1]):
            continue
        out.append((argv[1].lstrip("./") if argv[1].startswith("./") else argv[1], cmd.words[2:], cmd, block))
    return out


def check_references(lab: Lab, synth_templates) -> Result:
    r = Result("references")
    if lab.page_text is None:
        r.status = "SKIP"
        r.note = "no page"
        return r
    path = rel(lab.page)
    n = 0
    # 1. repo paths in code (tool scripts run on the page are checked under 2)
    seen = set()
    tool_scripts = {script for script, _, _, _ in tool_invocations(lab)}
    for b in lab.parser.blocks:
        if not b.inline and b.lang not in ("bash", "sh", "zsh", "shell", "console", "python", "typescript", ""):
            continue
        for m in REPO_PATH.finditer(b.text):
            p = m.group(1).rstrip(".")
            if any(ch in p for ch in "*$<>{}") or PH_OPEN in p:
                continue
            ln = b.line + b.text.count("\n", 0, m.start())
            key = (p, ln)
            if key in seen:
                continue
            seen.add(key)
            n += 1
            if p in tool_scripts:
                continue
            if any(p == g or p.startswith(g + "/") for g in GENERATED_PATHS):
                r.checked.append(f"{p} (generated at run time, not checked)")
                continue
            if not (REPO / p).exists():
                r.fail(f"{path}:{ln}", p, "this path does not exist in the repository")
            else:
                r.checked.append(p)
    # 2. tool subcommands
    jobs = {}
    for script, words, cmd, block in tool_invocations(lab):
        n += 1
        where = lab.where(block, cmd)
        if not (REPO / script).is_file():
            r.fail(where, cmd.text, f"{script} does not exist")
            continue
        args = []
        for w in words:
            if w.value.startswith("-") or w.placeholder:
                break
            args.append(w.value)
        if not args:
            continue
        jobs.setdefault((script, tuple(args)), []).append((where, cmd.text))

    def try_help(item):
        (script, args) = item
        rc, out, err = run([str(VENV_PY), script, *args, "--help"], timeout=40,
                           env=safe_env({"AWS_ENDPOINT_URL": BLACKHOLE, "AWS_DEFAULT_REGION": "us-west-2"}, home=_tmp_home()))
        return rc, err or out

    with futures.ThreadPoolExecutor(max_workers=6) as pool:
        for item, (rc, msg) in zip(jobs, pool.map(try_help, list(jobs))):
            script, args = item
            for where, text in jobs[item]:
                if rc == 0:
                    r.checked.append(f"python {script} {' '.join(args)} --help")
                else:
                    r.fail(where, text, f"`python {script} {' '.join(args)} --help` exited {rc}: {_tail(msg, 2)}")
    # 3. stacks and faults
    cdk = cdk_invocations(lab)
    manifest = lab.load_manifest() if (cdk and lab.nn not in NO_STACK_LABS) else None
    stacks = {s["id"] for s in (manifest or {}).get("stacks", [])}
    faults = set((manifest or {}).get("faults", []))
    full = lab.load_full_manifest() if cdk else None
    owner = {s["id"]: labid for labid, e in (full or {}).items() for s in e.get("stacks", [])}
    for verb, names, contexts, cmd, block in cdk:
        where = lab.where(block, cmd)
        if verb in ("deploy", "destroy", "diff", "synth", "watch"):
            for name, w in names:
                if w.placeholder:
                    r.warn(where, cmd.text, f"stack name comes from {', '.join(w.vars)}; not checked")
                    continue
                n += 1
                if name in stacks:
                    r.checked.append(f"stack {name}")
                elif name in owner:
                    r.checked.append(f"stack {name} (defined by {owner[name]})")
                    faults |= set(full[owner[name]].get("faults", []))
                elif manifest is None and full is None:
                    r.warn(where, name, f"cannot check the stack name: {lab.manifest_error or lab.full_manifest_error or 'no manifest'}")
                else:
                    known = ", ".join(sorted(stacks)) or "none"
                    msg = (f"no lab defines stack {name!r} (this lab's stacks: {known})"
                           + ("" if full is not None else f"; the full manifest is unavailable: {lab.full_manifest_error}"))
                    if lab.strict or _stack_lab(name) == lab.labid:
                        r.fail(where, cmd.text, msg)
                    else:
                        r.warn(where, cmd.text, msg + " (fails under --strict, once every lab exists)")
        for value, w in contexts:
            if value.startswith("fault="):
                n += 1
                fault = value.split("=", 1)[1]
                if w.placeholder:
                    r.warn(where, cmd.text, "fault name comes from a placeholder; not checked")
                elif manifest is None:
                    r.warn(where, value, f"cannot check the fault: {lab.manifest_error or 'no manifest'}")
                elif fault not in faults:
                    r.fail(where, cmd.text, f"fault {fault!r} is not exported by infra/lib/{lab.labid}/register.ts ({', '.join(sorted(faults)) or 'no faults'})")
                else:
                    r.checked.append(f"fault {fault}")
    # 3b. session stacks deployed are destroyed; platform stacks are destroyed only when retired
    kinds = {s["id"]: stack_kind(s) for e in (full or {}).values() for s in e.get("stacks", [])}
    kinds.update({s["id"]: stack_kind(s) for s in (manifest or {}).get("stacks", [])})
    retires = set((manifest or {}).get("retires", []) or [])
    events = []
    for verb, names, contexts, cmd, block in cdk:
        line = block.line + cmd.line
        for name, w in names:
            if not w.placeholder and verb in ("deploy", "destroy"):
                events.append((line, verb, name, lab.where(block, cmd), cmd.text))
    offs = [b.line + c.line for c, b in lab.all_commands() if _is_tool(c, "courtside.py", "off")]
    for problem in session_pairing(events, offs, kinds, retires, manifest is not None and "retires" in manifest):
        r.fail(*problem)
    n += len(events)
    # 4. output keys
    keys_used = []
    for cmd, block in lab.all_commands():
        q = option_value(cmd.argv, "--query") if is_aws(cmd) else None
        for m in re.finditer(r"OutputKey\s*==\s*[`'\"]([^`'\"]+)[`'\"]", q or ""):
            keys_used.append((m.group(1), lab.where(block, cmd), cmd.text))
    if keys_used:
        templates = synth_templates() if synth_templates else None
        known = set()
        for t in templates or []:
            try:
                known |= set(json.loads(Path(t).read_text()).get("Outputs", {}))
            except (OSError, ValueError):
                pass
        for key, where, text in keys_used:
            n += 1
            if PLACEHOLDER in key:
                continue
            if not templates:
                r.warn(where, key, "cannot check the output key: no synthesized template (see the synth check)")
            elif key not in known:
                r.fail(where, text, f"no stack of this lab has a CloudFormation output {key!r}")
            else:
                r.checked.append(f"output {key}")
    r.count = n
    return r


def check_cli(lab: Lab) -> Result:
    r = Result("cli")
    if lab.page_text is None:
        r.status = "SKIP"
        r.note = "no page"
        return r
    aws_cmds = [(c, b) for c, b in lab.all_commands() if is_aws(c)]
    default_uses = 0
    for cmd, block in aws_cmds:
        problem, prof = profile_problem(cmd)
        if problem:
            r.fail(lab.where(block, cmd), cmd.text, problem)
        if prof == "default":
            default_uses += 1
    # zsh globbing and brace expansion (the contract's shell is zsh)
    for cmd, block in aws_cmds:
        for w in cmd.words:
            why = w.zsh_expands()
            if why:
                k = cmd.words.index(w)
                if (k > 0 and cmd.argv[k - 1] == "--query") or w.raw.startswith("--query="):
                    why = ("unquoted --query: zsh treats [ ] ? and * as glob characters (\"no matches found\"); "
                           "put the whole expression in single quotes")
                r.fail(lab.where(block, cmd), w.raw, why)
    # CDK commands that touch an account must name the sandbox profile
    for verb, names, contexts, cmd, block in cdk_invocations(lab):
        if verb in ("deploy", "destroy", "diff", "bootstrap", "watch", "import", "drift") and option_value(cmd.argv, "--profile") != "sandbox":
            r.fail(lab.where(block, cmd), cmd.text, "CDK commands that reach an account must pass --profile sandbox")
    # parse every distinct command
    to_parse = []
    for cmd, block in aws_cmds:
        svc, op = aws_service_op(cmd.argv)
        if (svc, op) in INTERACTIVE or (svc == "configure" and op is None):
            r.warn(lab.where(block, cmd), cmd.text, "interactive command; not run through the parser")
            continue
        to_parse.append((cmd, block, for_parse(cmd)))
    distinct = {}
    for _, _, argv in to_parse:
        distinct.setdefault(json.dumps(argv), argv)
    keys = list(distinct)
    results = dict(zip(keys, cli_parse([distinct[k] for k in keys])))
    cached = sum(1 for v in results.values() if v and v.get("cached"))
    for cmd, block, argv in to_parse:
        res = results[json.dumps(argv)]
        where = lab.where(block, cmd)
        verdict, msg = classify_cli(cmd, res)
        if verdict == "fail":
            r.fail(where, cmd.text, f"AWS CLI rejects it: {msg}")
        elif verdict == "warn":
            r.warn(where, cmd.text, msg)
        else:
            r.checked.append(f"{where} aws {' '.join(cmd.argv[1:3])}: {msg}")
        # --query
        q_word = next((cmd.words[k + 1] for k, a in enumerate(cmd.argv) if a == "--query" and k + 1 < len(cmd.words)), None)
        if q_word is not None:
            info = res.get("info") or {}
            svc = info.get("service") if info.get("kind") == "api" else None
            op = info.get("operation") if info.get("kind") == "api" else None
            cli_said_query = verdict == "fail" and "--query" in msg
            for qp in check_query(q_word.value, svc, op):
                if cli_said_query and "does not compile" in qp.message:
                    continue
                if qp.certain:
                    r.fail(where, f"--query {q_word.raw}", qp.message)
                else:
                    r.warn(where, f"--query {q_word.raw}", qp.message)
            r.checked.append(f"{where} --query {q_word.raw}" + (f" against {svc}.{op} output" if svc else " (compiled only)"))
    r.count = len(aws_cmds)
    r.info.append(f"{len(aws_cmds)} aws commands ({len(distinct)} distinct, {cached} from cache), "
                  f"{default_uses} use --profile default")
    return r


def check_tsc(lab: Lab) -> Result:
    r = Result("tsc")
    t0 = time.time()
    rc, out, err = run([*npx("tsc"), "--noEmit", "--pretty", "false"], cwd=INFRA, timeout=600, env=safe_env(home=_tmp_home()))
    text = out + err
    diag = re.compile(r"^(?P<file>[^\s(:][^(:]*?)(?:\((?P<l1>\d+),(?P<c1>\d+)\)|:(?P<l2>\d+):(?P<c2>\d+))\s*[:-]\s*error (?P<code>TS\d+):\s*(?P<msg>.*)$")
    mine, other, total = 0, 0, 0
    for line in text.splitlines():
        m = diag.match(line.strip())
        if not m:
            continue
        total += 1
        f = m.group("file").replace("\\", "/")
        ln = m.group("l1") or m.group("l2")
        if f.startswith(f"lib/{lab.labid}/"):
            mine += 1
            r.fail(f"infra/{f}:{ln}", m.group("code"), m.group("msg"))
        else:
            other += 1
            r.checked.append(f"(elsewhere) infra/{f}:{ln} {m.group('code')}")
    if rc not in (0, 1, 2) or (rc != 0 and total == 0):
        r.fail("infra", "npx tsc --noEmit", f"tsc did not run cleanly (exit {rc}): {_tail(text)}")
    r.count = total
    r.info.append(f"{mine} diagnostics in infra/lib/{lab.labid}/, {other} elsewhere (ignored: other agents may be mid-edit)")
    r.note = f"{mine} in lab, {other} elsewhere"
    r.own_seconds = time.time() - t0
    return r


def synth_variants(manifest):
    v = [("clean", []), ("solutions", ["-c", "solutions=true"])]
    for f in manifest.get("faults", []):
        v.append((f"fault-{f}", ["-c", f"fault={f}"]))
    return v


def run_dir(lab: Lab) -> Path:
    if not hasattr(lab, "_run_dir"):
        base = WORK / lab.labid
        base.mkdir(parents=True, exist_ok=True)
        # Clear out runs of this lab older than two hours; keep anything recent (another run may use it).
        for old in base.glob("run-*"):
            try:
                if time.time() - old.stat().st_mtime > 7200:
                    shutil.rmtree(old, ignore_errors=True)
            except OSError:
                pass
        lab._run_dir = Path(tempfile.mkdtemp(prefix=f"run-{time.strftime('%H%M%S')}-", dir=base))
    return lab._run_dir


def check_synth(lab: Lab) -> Result:
    r = Result("synth")
    manifest = lab.load_manifest()
    if manifest is None:
        r.fail(f"infra/lib/{lab.labid}/", "", f"cannot list the lab's stacks: {lab.manifest_error}")
        return r
    stacks = [s["id"] for s in manifest.get("stacks", [])]
    if not stacks:
        r.fail(f"infra/lib/{lab.labid}/register.ts", "", "register() adds no stacks")
        return r
    variants = synth_variants(manifest)
    out_root = run_dir(lab)

    def synth(variant):
        name, ctx = variant
        out = out_root / name
        cmd = [*npx("cdk"), "synth", "--app", "npx tsx bin/app.ts", "-q", "--output", str(out),
               "--no-notices", "--no-version-reporting", "--no-path-metadata", "--no-asset-metadata", *ctx]
        t0 = time.time()
        rc, so, se = run(cmd, cwd=INFRA, timeout=600,
                         env=safe_env({"COURTSIDE_LABS": lab.labid, "AWS_ENDPOINT_URL": BLACKHOLE,
                                       "AWS_REGION": "us-west-2"}, home=_tmp_home()))
        return name, ctx, out, rc, so + se, time.time() - t0

    with futures.ThreadPoolExecutor(max_workers=min(4, len(variants))) as pool:
        for name, ctx, out, rc, text, secs in pool.map(synth, variants):
            label = f"cdk synth {' '.join(ctx) or '(clean)'}"
            if rc != 0:
                r.fail(f"infra/lib/{lab.labid}/", label, f"synth failed (exit {rc}): {_tail(text, 8)}")
                continue
            missing = [s for s in stacks if not (out / f"{s}.template.json").exists()]
            if missing:
                r.fail(f"infra/lib/{lab.labid}/", label, f"no template for {', '.join(missing)} in {out}")
                continue
            lab.synth_dirs[name] = out
            r.checked.append(f"{label}: {len(stacks)} template(s) in {out} ({secs:.1f}s)")
    r.count = len(variants)
    lab.synth_ok = not r.failures
    r.info.append(f"stacks: {', '.join(stacks)}; variants: {', '.join(v for v, _ in variants)}; output under {out_root}")
    return r


def lab_templates(lab: Lab, variants=None):
    out = []
    manifest = lab.manifest or {}
    for name, d in lab.synth_dirs.items():
        if variants and name not in variants:
            continue
        for s in manifest.get("stacks", []):
            t = d / f"{s['id']}.template.json"
            if t.exists():
                out.append(t)
    return out


def check_lint(lab: Lab) -> Result:
    r = Result("lint")
    templates = lab_templates(lab)
    if not templates:
        r.status = "SKIP" if not lab.synth_dirs else "FAIL"
        r.note = "no synthesized templates (run the synth check)"
        if r.status == "FAIL":
            r.fail("", "", r.note)
        return r
    # identical templates (a fault that changes another stack) are linted once
    by_hash = {}
    for t in templates:
        by_hash.setdefault(hashlib.sha256(t.read_bytes()).hexdigest(), []).append(t)
    unique = [ts[0] for ts in by_hash.values()]
    cfn_lint = VENV_PY.parent / "cfn-lint"
    rc, out, err = run([str(cfn_lint), "--format", "json", "--regions", "us-west-2", "us-east-1", "--", *map(str, unique)],
                       timeout=600, env=safe_env(home=_tmp_home()))
    try:
        matches = json.loads(out) if out.strip() else []
    except ValueError:
        r.fail("", "cfn-lint", f"cfn-lint did not produce JSON (exit {rc}): {_tail(err or out)}")
        return r
    for m in matches:
        f = Path(m.get("Filename", ""))
        variant = f.parent.name
        loc = m.get("Location", {})
        path_bits = "/".join(str(x) for x in loc.get("Path", []) or [])
        where = f"{variant}/{f.name}:{loc.get('Start', {}).get('LineNumber', 0)}"
        rule = m.get("Rule", {}).get("Id", "?")
        msg = f"{rule}: {m.get('Message', '')}" + (f" (at {path_bits})" if path_bits else "")
        level = m.get("Level", "")
        if level == "Error":
            r.fail(where, "", msg)
        elif level == "Warning":
            r.warn(where, "", msg)
        else:
            r.info.append(f"{where} {msg}")
    if rc != 0 and not matches:
        r.fail("", "cfn-lint", f"cfn-lint exited {rc}: {_tail(err)}")
    r.count = len(unique)
    for t in unique:
        r.checked.append(rel(t))
    r.info.append(f"{len(unique)} distinct template(s) of {len(templates)} linted")
    return r


def lab_python_files(lab: Lab):
    files = sorted((REPO / "tools").glob(f"{lab.labid}.py")) + sorted((REPO / "tools").glob(f"{lab.labid}_*.py"))
    for d in (REPO / "src" / lab.labid, REPO / "tests" / lab.labid):
        if d.is_dir():
            files += sorted(p for p in d.rglob("*.py") if "__pycache__" not in p.parts)
    return files


def check_python(lab: Lab) -> Result:
    r = Result("python")
    files = lab_python_files(lab)
    if lab.nn in NO_STACK_LABS and not files:
        r.status = "SKIP"
        r.note = "lab has no code"
        return r
    n = 0
    for f in files:
        n += 1
        try:
            compile(f.read_text(encoding="utf-8"), str(f), "exec")
            r.checked.append(f"compiles: {rel(f)}")
        except SyntaxError as exc:
            r.fail(f"{rel(f)}:{exc.lineno}", (exc.text or "").strip(), f"does not compile: {exc.msg}")
    env = safe_env({"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
                    "AWS_DEFAULT_REGION": "us-west-2", "AWS_REGION": "us-west-2"}, home=_tmp_home())
    tests = REPO / "tests" / lab.labid
    if not tests.is_dir() or not any(tests.rglob("test_*.py")):
        r.fail(f"tests/{lab.labid}/", "", "the lab has no tests (tests/labNN/test_*.py)")
    else:
        n += 1
        rc, out, err = run([str(VENV_PY), "-m", "pytest", f"tests/{lab.labid}", "-q", "-p", "no:cacheprovider"],
                           timeout=600, env=env)
        last = _tail(out, 1)
        if rc != 0:
            failed = [l for l in out.splitlines() if l.startswith(("FAILED", "ERROR"))]
            for l in failed[:15]:
                r.fail(f"tests/{lab.labid}", "", l)
            if not failed:
                r.fail(f"tests/{lab.labid}", "pytest", f"pytest exited {rc}: {_tail(out + err)}")
        r.info.append(f"pytest: {last}")
    tool = REPO / "tools" / f"{lab.labid}.py"
    if tool.exists():
        n += 1
        rc, out, err = run([str(VENV_PY), str(tool), "--help"], timeout=40,
                           env=safe_env({"AWS_ENDPOINT_URL": BLACKHOLE}, home=_tmp_home()))
        if rc != 0:
            r.fail(rel(tool), "--help", f"exited {rc} with no credentials: {_tail(err or out, 3)}")
        else:
            r.checked.append(f"{rel(tool)} --help")
        shapes = [["check", "all"]]
        manifest = lab.load_manifest()
        if manifest and any(stack_kind(s) == "platform" for s in manifest.get("stacks", [])):
            shapes.append(["catchup"])
        for args in shapes:
            n += 1
            rc, out, err = run([str(VENV_PY), str(tool), *args, "--help"], timeout=40,
                               env=safe_env({"AWS_ENDPOINT_URL": BLACKHOLE}, home=_tmp_home()))
            if rc != 0:
                r.fail(rel(tool), " ".join(args), f"`{rel(tool)} {' '.join(args)} --help` exited {rc}: {_tail(err or out, 2)}"
                       + " (section 6: every tool has `check all`; a lab with a platform stack has `catchup`)")
            else:
                r.checked.append(f"{rel(tool)} {' '.join(args)} --help")
    elif lab.nn not in NO_STACK_LABS:
        r.fail(f"tools/{lab.labid}.py", "", "the lab's tool does not exist")
    sys.path.insert(0, str(REPO / "tools"))
    import check_boto_calls

    targets = [f for f in files if not rel(f).startswith("tests/")]
    if targets:
        findings, checked, errors = check_boto_calls.scan_paths(targets)
        for fd in findings:
            r.fail(f"{rel(fd.path)}:{fd.line}", fd.text, fd.message)
        for e in errors:
            r.fail("", "", e)
        r.checked += [f"boto3 {c}" for c in checked]
        r.info.append(f"{len(checked)} boto3 calls checked statically")
        n += len(checked)
    r.count = n
    return r


# =========================================================================== platform model (contract sections 1, 5, 7)

def _is_tool(cmd: Command, script: str, *args: str) -> bool:
    """`python tools/<script> <args…>`."""
    a = cmd.argv
    return (len(a) >= 2 + len(args) and re.fullmatch(r"(?:\S*/)?python3?(?:\.\d+)?", a[0]) is not None
            and a[1].lstrip("./") == f"tools/{script}" and a[2:2 + len(args)] == list(args))


def _stack_lab(name: str):
    """lab id a stack name obviously belongs to (old LabNN-… names), else None."""
    m = re.match(r"Lab(\d\d)-", name)
    return f"lab{m.group(1)}" if m else None


def stack_kind(stack: dict) -> str:
    """'platform' | 'session' | 'unknown', from the manifest's kind or else the name prefix."""
    kind = stack.get("kind")
    if kind in ("platform", "session"):
        return kind
    sid = stack.get("id", "")
    if sid.startswith("Courtside-"):
        return "platform"
    if sid.startswith("Session-"):
        return "session"
    return "unknown"


def session_pairing(events, offs, kinds, retires, has_retires):
    """Problems as (where, text, message).

    events: (line, 'deploy'|'destroy', stack, where, text) in page order;
    offs: lines of `courtside.py off`; kinds: stack -> kind; retires: this lab's retired stacks.
    """
    import fnmatch

    problems = []
    for line, verb, name, where, text in events:
        kind = kinds.get(name) or stack_kind({"id": name})
        if verb == "deploy" and kind == "session":
            later = [e for e in events if e[1] == "destroy" and e[0] > line and fnmatch.fnmatchcase(name, e[2])]
            if not later and not any(o > line for o in offs):
                problems.append((where, text, f"session stack {name} is deployed here but never destroyed later on the page "
                                 "(`cdk destroy … " + name + "` or `python tools/courtside.py off`)"))
        if verb == "destroy" and kind == "platform" and name not in retires:
            extra = "" if has_retires else " (the manifest has no `retires` list yet)"
            problems.append((where, text, f"platform stack {name} is destroyed, but this lab does not retire it{extra}: "
                             "platform stacks stay deployed"))
    return problems


def _contract_text() -> str:
    try:
        return (REPO / "docs" / "lab-contract.md").read_text(encoding="utf-8")
    except OSError:
        return ""


def _md_table(text: str, heading: str):
    """Rows (list of cell strings) of the first Markdown table after a heading containing `heading`."""
    m = re.search(rf"^#+ .*{re.escape(heading)}.*$", text, re.M)
    if not m:
        return None
    rows = []
    started = False
    for line in text[m.end():].splitlines():
        if line.startswith("|"):
            started = True
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells):
                continue
            rows.append(cells)
        elif started:
            break
        elif line.startswith("#"):
            break
    return rows[1:] if rows else None  # drop the header


def contract_params(text: str | None = None):
    """{key: (labid, stack)} from "Cross-lab platform parameters"."""
    rows = _md_table(text if text is not None else _contract_text(), "Cross-lab platform parameters")
    if rows is None:
        return None
    out = {}
    for cells in rows:
        if len(cells) < 2:
            continue
        keys = re.findall(r"`([^`]+)`", cells[0])
        lab_m = re.search(r"Lab\s+(\d+)", cells[1])
        stack_m = re.search(r"`([^`]+)`", cells[1])
        labid = f"lab{int(lab_m.group(1)):02d}" if lab_m else None
        for k in keys:
            out[k.strip("/")] = (labid, stack_m.group(1) if stack_m else None)
    return out


def contract_routes(text: str | None = None):
    """[(labid, method, path, iam, panel)] from "The shared API"."""
    rows = _md_table(text if text is not None else _contract_text(), "The shared API")
    if rows is None:
        return None
    out = []
    for cells in rows:
        if len(cells) < 3:
            continue
        lab_m = re.search(r"\d+", cells[1])
        panel_m = re.search(r"`([^`]+)`", cells[2])
        if not lab_m:
            continue
        labid = f"lab{int(lab_m.group(0)):02d}"
        for m in re.finditer(r"`([A-Z]+) (/[^`]*)`(\s*\(IAM\))?", cells[0]):
            out.append((labid, m.group(1), m.group(2), bool(m.group(3)), panel_m.group(1) if panel_m else None))
    return out


def _templates_by_stack(lab: Lab):
    """{variant: {stack_id: template dict}} for this lab's synthesized templates."""
    out = {}
    for variant, d in lab.synth_dirs.items():
        for s in (lab.manifest or {}).get("stacks", []):
            t = d / f"{s['id']}.template.json"
            try:
                out.setdefault(variant, {})[s["id"]] = json.loads(t.read_text())
            except (OSError, ValueError):
                pass
    return out


def ensure_templates(lab: Lab) -> bool:
    """Make sure at least the clean variant is synthesized (when synth was not selected)."""
    if not lab.synth_dirs and lab.load_manifest() is not None:
        check_synth_clean(lab)
    return bool(lab.synth_dirs)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def billing_problems(template: dict):
    """(logical_id, type, 'fail'|'warn', message) for what bills while idle in one template."""
    out = []
    res = template.get("Resources", {}) or {}
    always = {
        "AWS::EC2::NatGateway": "NAT gateway (hourly)",
        "AWS::EC2::EIP": "Elastic IP (hourly for public IPv4)",
        "AWS::ElasticLoadBalancingV2::LoadBalancer": "load balancer (hourly)",
        "AWS::ElasticLoadBalancing::LoadBalancer": "classic load balancer (hourly)",
        "AWS::EC2::Instance": "EC2 instance (hourly)",
        "AWS::ECS::Service": "ECS service (its tasks bill while running)",
        "AWS::RDS::DBProxy": "RDS Proxy (hourly per vCPU)",
        "AWS::ElastiCache::CacheCluster": "ElastiCache (hourly)",
        "AWS::ElastiCache::ReplicationGroup": "ElastiCache (hourly)",
        "AWS::ElastiCache::ServerlessCache": "ElastiCache Serverless (minimum storage billed)",
        "AWS::WAFv2::WebACL": "WAF web ACL (monthly)",
        "AWS::WAF::WebACL": "WAF web ACL (monthly)",
        "AWS::WAFRegional::WebACL": "WAF web ACL (monthly)",
        "AWS::Route53::HostedZone": "hosted zone (monthly)",
        "AWS::Route53::HealthCheck": "Route 53 health check (monthly)",
    }
    alarms = dashboards = 0
    for lid, r in res.items():
        t = r.get("Type", "")
        props = r.get("Properties", {}) or {}
        if t in always:
            out.append((lid, t, "fail", always[t]))
        elif t == "AWS::AutoScaling::AutoScalingGroup":
            mn = _num(props.get("MinSize"))
            if mn is None:
                out.append((lid, t, "warn", f"Auto Scaling group with a MinSize that is not a literal ({props.get('MinSize')!r})"))
            elif mn > 0:
                out.append((lid, t, "fail", f"Auto Scaling group with MinSize {props.get('MinSize')} (instances bill hourly)"))
        elif t == "AWS::RDS::DBInstance":
            cls = props.get("DBInstanceClass")
            if cls != "db.serverless":
                out.append((lid, t, "fail", f"RDS instance of class {cls!r} (only db.serverless can scale to zero)"))
        elif t == "AWS::RDS::DBCluster":
            sv2 = props.get("ServerlessV2ScalingConfiguration") or {}
            mn = _num(sv2.get("MinCapacity")) if sv2 else None
            if sv2 and (mn is None or mn > 0):
                out.append((lid, t, "fail", f"Aurora Serverless v2 MinCapacity {sv2.get('MinCapacity')!r}: must be 0 so the cluster pauses"))
        elif t == "AWS::EC2::VPCEndpoint":
            vt = props.get("VpcEndpointType", "Gateway")
            if vt != "Gateway":
                out.append((lid, t, "fail", f"{vt} VPC endpoint (hourly per AZ); only gateway endpoints are free"))
        elif t == "AWS::Kinesis::Stream":
            mode = (props.get("StreamModeDetails") or {}).get("StreamMode", "PROVISIONED")
            if mode != "ON_DEMAND":
                out.append((lid, t, "fail", "provisioned Kinesis stream (hourly per shard)"))
        elif t in ("AWS::DynamoDB::Table", "AWS::DynamoDB::GlobalTable"):
            mode = props.get("BillingMode", "PROVISIONED")
            if mode != "PAY_PER_REQUEST":
                out.append((lid, t, "fail", f"DynamoDB table with BillingMode {mode} (provisioned capacity bills hourly); use PAY_PER_REQUEST"))
        elif t == "AWS::KMS::Key":
            out.append((lid, t, "warn", "KMS key (about a dollar a month)"))
        elif t == "AWS::SecretsManager::Secret":
            out.append((lid, t, "warn", "Secrets Manager secret (monthly fee)"))
        elif t == "AWS::CloudWatch::Alarm" or t == "AWS::CloudWatch::CompositeAlarm":
            alarms += 1
        elif t == "AWS::CloudWatch::Dashboard":
            dashboards += 1
    if alarms > 10:
        out.append(("", "AWS::CloudWatch::Alarm", "warn", f"{alarms} alarms: beyond ten, alarms cost a little each month"))
    if dashboards > 3:
        out.append(("", "AWS::CloudWatch::Dashboard", "warn", f"{dashboards} dashboards: beyond three, dashboards cost a little each month"))
    return out


def check_billing(lab: Lab) -> Result:
    r = Result("billing")
    manifest = lab.load_manifest()
    if manifest is None:
        r.fail(f"infra/lib/{lab.labid}/", "", f"cannot list the lab's stacks: {lab.manifest_error}")
        return r
    stacks = manifest.get("stacks", [])
    for s in stacks:
        k = stack_kind(s)
        if k == "unknown":
            r.fail(f"infra/lib/{lab.labid}/register.ts", s["id"], "stack name must start with Courtside- (platform) or Session- (session)")
        elif s.get("kind") and not s["id"].startswith({"platform": "Courtside-", "session": "Session-"}[k]):
            r.fail(f"infra/lib/{lab.labid}/register.ts", s["id"], f"kind {k!r} does not match the name prefix")
    platform = [s["id"] for s in stacks if stack_kind(s) == "platform"]
    if not platform:
        r.note = "no platform stacks"
        r.count = len(stacks)
        return r
    if not ensure_templates(lab):
        r.fail("", "", "no synthesized templates to inspect (see the synth check)")
        return r
    seen = {}
    for variant, by_stack in _templates_by_stack(lab).items():
        for sid in platform:
            tpl = by_stack.get(sid)
            if tpl is None:
                continue
            for lid, t, level, msg in billing_problems(tpl):
                seen.setdefault((sid, lid, t, level, msg), []).append(variant)
            if variant == "clean" or (variant not in ("clean",) and "clean" not in lab.synth_dirs):
                counts = {}
                for res in (tpl.get("Resources") or {}).values():
                    counts[res.get("Type", "?")] = counts.get(res.get("Type", "?"), 0) + 1
                r.checked.append(f"{sid} contains: " + ", ".join(f"{t} ×{c}" for t, c in sorted(counts.items())))
    for (sid, lid, t, level, msg), variants in seen.items():
        where = f"{sid}.template.json" + (f" {lid}" if lid else "")
        vtxt = "" if len(variants) == len(lab.synth_dirs) else f" [only in: {', '.join(variants)}]"
        text = f"{t}{vtxt}"
        if level == "fail":
            r.fail(where, text, f"bills while idle in a platform stack: {msg}. Move it to a Session-… stack.")
        else:
            r.warn(where, text, msg)
    r.count = len(platform)
    r.info.append(f"platform stacks: {', '.join(platform)}; variants inspected: {', '.join(lab.synth_dirs)}")
    return r


# -- parameters

TS_PARAM_CALL = re.compile(r"\b(readParam|publishParam)\s*\(\s*[^,()]+(?:\([^()]*\))?\s*,\s*(?:(['\"`])([^'\"`]*)\2|PlatformParam\.(\w+)|([^,)]+))")


def platform_param_constants():
    """PlatformParam.NAME -> key, parsed from infra/lib/shared/platform.ts (None if unavailable)."""
    f = INFRA / "lib" / "shared" / "platform.ts"
    try:
        text = f.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"PlatformParam\s*=\s*\{(.*?)\}\s*(?:as\s+const)?\s*;", text, re.S)
    if not m:
        return None
    return {k: v.strip("/") for k, v in re.findall(r"(\w+)\s*:\s*['\"]([^'\"]+)['\"]", m.group(1))}


def ts_param_uses(lab: Lab):
    """[(verb, key or None, where, text)] from infra/lib/labNN/**/*.ts."""
    consts = platform_param_constants()
    out = []
    root = getattr(lab, "ts_root", None) or INFRA / "lib" / lab.labid
    for f in sorted(root.rglob("*.ts")) if root.is_dir() else []:
        text = f.read_text(encoding="utf-8", errors="replace")
        for m in TS_PARAM_CALL.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            where = f"{rel(f)}:{line}"
            verb = "read" if m.group(1) == "readParam" else "publish"
            snippet = text[m.start():text.find(")", m.end()) + 1 or m.end()]
            if m.group(3) is not None and "${" not in m.group(3):
                out.append((verb, m.group(3).strip("/").removeprefix("courtside/"), where, snippet))
            elif m.group(4):
                key = (consts or {}).get(m.group(4))
                out.append((verb, key, where, snippet if key else f"PlatformParam.{m.group(4)}"))
            else:
                out.append((verb, None, where, snippet))
    return out


def py_param_writes(lab: Lab, own_prefix: str) -> set:
    """Keys under the lab's own prefix that its Python writes itself with ``put_parameter``.

    A lab tool may keep a record of its own (Lab 10 notes when the bad write ran in
    ``/courtside/lab10/bad-write``). No template publishes such a key, and none should.
    """
    files = getattr(lab, "py_files", None) or [f for f in lab_python_files(lab) if not rel(f).startswith("tests/")]
    keys = set()
    for f in files:
        try:
            src = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if "put_parameter" in src:
            keys.update(re.findall(r"/courtside/(" + re.escape(own_prefix) + r"[A-Za-z0-9_./-]+)", src))
    return keys


def py_param_reads(lab: Lab):
    """[(key, where, text)]: platform_param(s)(…, 'key') calls and '/courtside/…' literals in the lab's Python."""
    import ast

    out = []
    files = getattr(lab, "py_files", None) or [f for f in lab_python_files(lab) if not rel(f).startswith("tests/")]
    for f in files:
        try:
            src = f.read_text(encoding="utf-8")
            tree = ast.parse(src)
        except (SyntaxError, OSError, UnicodeDecodeError):
            continue
        lines = src.splitlines()
        in_calls = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
                if fn in ("platform_param", "platform_params"):
                    for a in list(node.args) + [k.value for k in node.keywords]:
                        for c in ast.walk(a):
                            if isinstance(c, ast.Constant) and isinstance(c.value, str) and "/" in c.value:
                                in_calls.add(id(c))
                                out.append((c.value.strip("/").removeprefix("courtside/"), f"{rel(f)}:{node.lineno}",
                                            lines[node.lineno - 1].strip()))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("/courtside/")
                    and id(node) not in in_calls and "{" not in node.value):
                out.append((node.value.removeprefix("/courtside/").strip("/"), f"{rel(f)}:{node.lineno}",
                            lines[node.lineno - 1].strip()))
    return out


def _render_name(v):
    """A parameter Name from a template: a literal, or a Fn::Join of literals; else None."""
    if isinstance(v, str):
        return v
    if isinstance(v, dict) and "Fn::Join" in v:
        sep, parts = v["Fn::Join"]
        if all(isinstance(p, str) for p in parts):
            return sep.join(parts)
    return None


def published_params(template: dict):
    names, unknown = set(), 0
    for r in (template.get("Resources") or {}).values():
        if r.get("Type") == "AWS::SSM::Parameter":
            n = _render_name((r.get("Properties") or {}).get("Name"))
            if n is None:
                unknown += 1
            else:
                names.add(n)
    return names, unknown


def check_params(lab: Lab) -> Result:
    r = Result("params")
    table = contract_params()
    if table is None:
        r.fail("docs/lab-contract.md", "", "could not find the \"Cross-lab platform parameters\" table")
        return r
    own_prefix = f"{lab.labid}/"
    reads = [(k, w, t, "ts") for v, k, w, t in ts_param_uses(lab) if v == "read"]
    reads += [(k, w, t, "py") for k, w, t in py_param_reads(lab)]
    for v, k, w, t in ts_param_uses(lab):
        if k is None:
            r.warn(w, t, "parameter key is not a literal or a known PlatformParam constant; not checked")
    n = 0
    read_keys = set()
    for key, where, text, _ in reads:
        if key is None:
            continue
        n += 1
        read_keys.add(key)
        if key in table or key.startswith(own_prefix):
            r.checked.append(f"reads /courtside/{key}" + (f" (published by {table[key][0]} {table[key][1]})" if key in table else ""))
        elif re.match(r"lab\d\d/", key):
            r.fail(where, text, f"/courtside/{key} is another lab's private parameter; only the contract's table is shared")
        else:
            r.fail(where, text, f"/courtside/{key} is not in the contract's cross-lab table and not under /courtside/{own_prefix}")
    for v, key, where, text in ts_param_uses(lab):
        if v == "publish" and key and key in table and table[key][0] != lab.labid:
            r.fail(where, text, f"/courtside/{key} is published by {table[key][0]} ({table[key][1]}) per the contract, not by {lab.labid}")
    mine = {k: st for k, (lb, st) in table.items() if lb == lab.labid}
    if mine:
        if lab.load_manifest() is None or not ensure_templates(lab):
            r.fail("", "", f"cannot check published parameters: {lab.manifest_error or 'no synthesized templates'}")
        else:
            tpls = _templates_by_stack(lab)
            variant = "clean" if "clean" in tpls else next(iter(tpls))
            for key, stack in sorted(mine.items()):
                n += 1
                tpl = tpls[variant].get(stack)
                if tpl is None:
                    r.fail(f"infra/lib/{lab.labid}/", stack, f"the contract says {stack} publishes /courtside/{key}, but the lab has no stack {stack}")
                    continue
                names, unknown = published_params(tpl)
                if f"/courtside/{key}" in names:
                    r.checked.append(f"{stack} publishes /courtside/{key}")
                elif unknown:
                    r.warn(f"{stack}.template.json", key, f"/courtside/{key} not found among literal names; {unknown} parameter name(s) are computed and could not be read")
                else:
                    r.fail(f"{stack}.template.json", key, f"{stack} must publish AWS::SSM::Parameter /courtside/{key} (contract table)")
    if lab.strict and read_keys:
        pubs = all_published_params(lab)
        if pubs is None:
            r.fail("", "", f"--strict: could not synthesize every lab to find publishers: {lab.full_synth_error}")
        else:
            own_written = py_param_writes(lab, own_prefix)
            for key in sorted(read_keys):
                if key in own_written:
                    r.checked.append(f"/courtside/{key} is written by this lab's own tool (put_parameter)")
                elif f"/courtside/{key}" not in pubs:
                    r.fail("", key, f"--strict: no lab's template publishes /courtside/{key}")
    r.count = n
    return r


def all_published_params(lab: Lab):
    """Every /courtside/… parameter in a clean synth of all labs (only under --strict)."""
    out = run_dir(lab) / "all-labs"
    rc, so, se = run([*npx("cdk"), "synth", "--app", "npx tsx bin/app.ts", "-q", "--output", str(out),
                      "--no-notices", "--no-version-reporting"], cwd=INFRA, timeout=900,
                     env=safe_env({"AWS_ENDPOINT_URL": BLACKHOLE}, home=_tmp_home()))
    if rc != 0:
        lab.full_synth_error = _tail(so + se)
        return None
    names = set()
    for t in out.glob("*.template.json"):
        try:
            names |= published_params(json.loads(t.read_text()))[0]
        except (OSError, ValueError):
            pass
    return names


# -- routes and panels

def template_routes(template: dict):
    out = []
    for lid, r in (template.get("Resources") or {}).items():
        if r.get("Type") == "AWS::ApiGatewayV2::Route":
            p = r.get("Properties") or {}
            out.append((lid, p.get("RouteKey"), p.get("AuthorizationType", "NONE")))
    return out


def check_routes(lab: Lab) -> Result:
    r = Result("routes")
    table = contract_routes()
    if table is None:
        r.fail("docs/lab-contract.md", "", "could not find \"The shared API\" table")
        return r
    rows = [row for row in table if row[0] == lab.labid]
    n = 0
    found = []
    if lab.load_manifest() is not None and ensure_templates(lab):
        tpls = _templates_by_stack(lab)
        variant = "clean" if "clean" in tpls else next(iter(tpls))
        for sid, tpl in tpls[variant].items():
            for lid, key, auth in template_routes(tpl):
                found.append((sid, lid, key, auth))
    elif rows:
        r.fail("", "", f"cannot read the lab's routes: {lab.manifest_error or 'no synthesized templates'}")
    for sid, lid, key, auth in found:
        n += 1
        where = f"{sid}.template.json {lid}"
        if not isinstance(key, str):
            r.warn(where, str(key), "route key is computed; not checked")
            continue
        method, _, path = key.partition(" ")
        if not path.startswith("/api/"):
            r.fail(where, key, "every route on the shared API starts with /api/ (contract section 5)")
        if method not in ("GET", "HEAD", "OPTIONS") and auth in (None, "NONE"):
            r.fail(where, f"{key} AuthorizationType={auth}", "a route that writes must require IAM (or a later lab's sign-in); public routes are read-only")
        if not any(f"{m} {p}" == key for lb, m, p, _, _ in rows):
            r.warn(where, key, f"route is not in the contract's shared-API table for {lab.labid}")
    for labid, method, path, iam, panel in rows:
        n += 1
        key = f"{method} {path}"
        hits = [f for f in found if f[2] == key]
        if not hits:
            r.fail(f"infra/lib/{lab.labid}/", key, "the contract's shared-API table gives this route to this lab, but no template has it (AWS::ApiGatewayV2::Route)")
        else:
            r.checked.append(f"route {key} in {hits[0][0]}")
            if iam and all(h[3] != "AWS_IAM" for h in hits):
                r.fail(f"{hits[0][0]}.template.json {hits[0][1]}", key, f"the contract marks this route (IAM) but its AuthorizationType is {hits[0][3]}")
    for panel in sorted({row[4] for row in rows if row[4]}):
        n += 1
        f = REPO / "src" / "web" / "panels" / f"{panel}.js"
        if not f.is_file():
            r.fail(rel(f), panel, "the lab's panel does not exist (contract section 7)")
        else:
            rc, out, err = run(["node", "--check", str(f)], timeout=30)
            if rc != 0:
                m = re.search(r":(\d+)", err)
                r.fail(f"{rel(f)}:{m.group(1) if m else 0}", panel, f"node --check: {_tail(err, 2)}")
            else:
                r.checked.append(f"{rel(f)} passes node --check")
        fx = REPO / "src" / "web" / "dev-fixtures" / panel
        if not fx.is_dir() or not any(p.is_file() for p in fx.rglob("*")):
            r.fail(rel(fx) + "/", panel, "the panel has no fixture file for offline use (python tools/webdev.py)")
        else:
            r.checked.append(f"{rel(fx)}/ has fixtures")
    if not rows and not found:
        r.note = "the lab has no shared-API routes"
    r.count = n
    return r


# =========================================================================== zsh is not bash (contract section 8)

SHELL_LANGS = ("bash", "sh", "zsh", "shell", "console")
# $NAME followed by :letter. zsh applies :r, :t, :h, :e, :l, :u, :a, :s… to the value; bash keeps the text.
ZSH_MODIFIER = re.compile(r"\$([A-Za-z_]\w*):([A-Za-z&]\w*)")


def find_comments(text: str):
    """[(0-based line, snippet, 'line'|'trailing')] for `#` comments outside quotes and heredoc bodies.

    Interactive zsh does not treat `#` as a comment (INTERACTIVE_COMMENTS is off by default).
    `$#`, `${#x}`, `a#b` and `#` inside quotes are not comments.
    """
    out = []
    lines = text.split("\n")
    quote = None
    heredocs = []
    k = 0
    while k < len(lines):
        line = lines[k]
        if heredocs and quote is None:
            delim, strip = heredocs[0]
            if (line.lstrip("\t") if strip else line).strip() == delim:
                heredocs.pop(0)
            k += 1
            continue
        i = 0
        continued = False
        while i < len(line):
            c = line[i]
            if quote == "'":
                if c == "'":
                    quote = None
            elif quote == '"':
                if c == "\\":
                    i += 1
                elif c == '"':
                    quote = None
            else:
                if c == "\\":
                    if i == len(line) - 1:
                        continued = True
                    i += 1
                elif c in "'\"":
                    quote = c
                elif c == "<" and line.startswith("<<", i) and not line.startswith("<<<", i):
                    m = re.match(r"<<(-?)\s*(['\"]?)([A-Za-z_][\w-]*)\2", line[i:])
                    if m:
                        heredocs.append((m.group(3), bool(m.group(1))))
                        i += m.end() - 1
                elif c == "#" and (i == 0 or line[i - 1] in " \t;&|(") and not line[:i].endswith("$"):
                    kind = "line" if not line[:i].strip() else "trailing"
                    out.append((k, line.strip() if kind == "line" else line[i:].strip(), kind))
                    break
            i += 1
        k += 1
    return out


_SCALAR_FUNCS = {"length", "join", "to_string", "to_number", "max", "min", "sum", "avg", "contains", "starts_with",
                 "ends_with", "type", "abs", "ceil", "floor", "not_null", "max_by", "min_by"}
_LIST_FUNCS = {"sort", "sort_by", "reverse", "keys", "values", "map", "to_array"}


def query_yields_list(expr: str, service=None, operation=None):
    """True when the expression's result is a list (several values with --output text), False when it
    is certainly a single value, None when that cannot be told."""
    import jmespath

    try:
        node = jmespath.compile(expr).parsed
    except Exception:
        return None

    def kind(n):
        t = n["type"]
        if t in ("projection", "filter_projection", "value_projection", "flatten", "multi_select_list"):
            return True
        if t in ("pipe", "subexpression", "index_expression"):
            return kind(n["children"][-1])
        if t in ("index", "literal", "comparator", "and_expression", "or_expression", "not_expression",
                 "multi_select_dict"):
            return False
        if t == "function_expression":
            if n["value"] in _SCALAR_FUNCS:
                return False
            if n["value"] in _LIST_FUNCS:
                return True
            return None
        if t in ("field", "current"):
            return None   # depends on the shape
        return None

    k = kind(node)
    if k is not None:
        return k
    shape = _output_shape(service, operation) if service and operation else None
    if shape is None:
        return None
    final = _walk(node, shape, [])
    if final is None:
        return None
    return final.type_name == "list"


CLI_TO_BOTO = {"s3api": "s3", "configservice": "config"}


def _operation_model(service: str, cli_op: str):
    try:
        import botocore.session
        from botocore import xform_name

        sess = _output_shape.__dict__.setdefault("session", botocore.session.get_session())
        model = sess.get_service_model(CLI_TO_BOTO.get(service, service))
        for name in model.operation_names:
            if xform_name(name, "-") == cli_op:
                return model.operation_model(name)
    except Exception:
        return None
    return None


def option_is_list(service: str, cli_op: str, option: str):
    """True/False from the botocore input shape; None when the operation or option is unknown."""
    model = _operation_model(service, cli_op)
    if model is None or model.input_shape is None:
        return None
    from botocore import xform_name

    for name, shape in model.input_shape.members.items():
        if "--" + xform_name(name, "-") == option:
            return shape.type_name == "list"
    return None


PLURAL_NAME = re.compile(r"(?i)(ids|arns|names|list|all|s)$")


def _source_kind(a: Assignment):
    """('certain'|'maybe'|None, description) for how many values an assignment can hold."""
    if a.array:
        return None, "array"
    best = None, ""
    for cmd in a.cmds:
        if not is_aws(cmd):
            continue
        svc, op = aws_service_op(cmd.argv)
        q = option_value(cmd.argv, "--query")
        text_out = option_value(cmd.argv, "--output") == "text"
        if not text_out:
            continue
        model = _operation_model(svc or "", op or "")
        yields = query_yields_list(q, model.service_model.service_name if model else None,
                                   model.name if model else None) if q else None
        if yields:
            return "certain", f"`aws {svc} {op} --query '{q}' --output text` returns a list"
        if yields is None:
            best = "maybe", f"`aws {svc} {op}` with --output text may print several values"
    if best[0] is None and a.cmds and not any(is_aws(c) for c in a.cmds):
        best = "maybe", f"${a.name} comes from `{_clip(a.cmds[0].text, 50)}`, which may print several values"
    if best[0] is None and a.cmds and re.search(r"(?i)(ids|arns)$", a.name):
        best = "maybe", f"${a.name} is named like a list"
    return best


def check_zsh(lab: Lab) -> Result:
    r = Result("zsh")
    if lab.page_text is None:
        r.status = "SKIP"
        r.note = "no page"
        return r
    n = 0
    # 1. comments in pasted blocks
    for b in lab.parser.blocks:
        if b.inline or b.nocopy or b.lang not in SHELL_LANGS:
            continue
        n += 1
        for k, snippet, kind in find_comments(b.text):
            what = "a comment line" if kind == "line" else "a trailing comment"
            r.fail(f"{rel(lab.page)}:{b.line + k}", snippet,
                   f"{what} in a block the learner pastes: interactive zsh does not treat # as a comment "
                   "(it runs it, or passes '#' and the words after it as arguments). Say it in the prose instead.")
    # 2. $NAME:x is a zsh history modifier ($ID:role loses ":r", $ACCOUNT:table loses ":t")
    for b in lab.parser.blocks:
        if b.inline or b.lang not in SHELL_LANGS:
            continue
        for k, line in enumerate(b.text.split("\n")):
            outside_single = re.sub(r"'[^']*'", "''", line)
            for m in ZSH_MODIFIER.finditer(outside_single):
                n += 1
                r.fail(f"{rel(lab.page)}:{b.line + k}", m.group(0),
                       f"zsh reads ':{m.group(2)[0]}' after ${m.group(1)} as a modifier and drops it from the text. "
                       f"Write ${{{m.group(1)}}}:{m.group(2)} instead.")
    # 3. several values in one variable passed to a list option
    events = []
    for b in lab.parser.blocks:
        if b.inline or b.lang not in SHELL_LANGS:
            continue
        _, assigns = extract_all(b.text)
        for a in assigns:
            events.append((b.line + a.line, 0, "assign", a, b))
    for cmd, b in lab.all_commands():
        if is_aws(cmd):
            events.append((b.line + cmd.line, 1, "use", cmd, b))
    events.sort(key=lambda e: (e[0], e[1]))
    defs = {}
    for line, _, kind, obj, b in events:
        if kind == "assign":
            defs[obj.name] = (_source_kind(obj), line, obj)
            continue
        cmd = obj
        svc, op = aws_service_op(cmd.argv)
        for k in range(1, len(cmd.argv) - 1):
            opt, w = cmd.argv[k], cmd.words[k + 1]
            if not opt.startswith("--") or "=" in opt:
                continue
            m = re.fullmatch(r'"?\$\{?([A-Za-z_]\w*)\}?"?', w.raw)
            if not m or m.group(1) not in defs:
                continue
            n += 1
            (src, why), def_line, a = defs[m.group(1)]
            if src is None:
                continue
            target = option_is_list(svc or "", op or "", opt)
            where = lab.where(b, cmd)
            fix = (f"zsh passes ${a.name} as ONE argument, not split into words. Put the $( … ) inline after {opt}, "
                   f"or use an array: {a.name.lower()}=($(…)) then {opt} \"${{{a.name.lower()}[@]}}\"")
            ctx = f"{opt} {w.raw}  (set on line {def_line}: {why})"
            if src == "certain" and target is True:
                r.fail(where, ctx, f"{opt} takes a list and ${a.name} holds several values. {fix}")
            elif (src == "certain" and target is None) or (src == "maybe" and target is True):
                r.warn(where, ctx, f"${a.name} may hold several values for {opt}. {fix}")
    r.count = n
    return r


# =========================================================================== main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check a Courtside lab without deploying it (see docs/lab-contract.md §7).")
    ap.add_argument("lab", help="two-digit lab number, e.g. 05")
    ap.add_argument("--only", help=f"comma-separated checks to run ({','.join(CHECKS)})")
    ap.add_argument("--skip", help="comma-separated checks to skip")
    ap.add_argument("-v", "--verbose", action="store_true", help="also list everything that was checked")
    ap.add_argument("--page", help="check this HTML file instead of the lab's page (for fixtures and drafts)")
    ap.add_argument("--strict", action="store_true",
                    help="final pass: a stack no lab defines fails (not warns), and every parameter read needs a publisher")
    args = ap.parse_args(argv)
    nn = args.lab.zfill(2)
    if not re.fullmatch(r"\d\d", nn):
        ap.error("lab must be a number like 05")
    selected = CHECKS[:]
    for opt, keep in ((args.only, True), (args.skip, False)):
        if opt:
            names = [x.strip() for x in opt.split(",") if x.strip()]
            bad = [x for x in names if x not in CHECKS + ["references", "refs"]]
            if bad:
                ap.error(f"unknown check(s): {', '.join(bad)}; choose from {', '.join(CHECKS)}")
            names = ["references" if x == "refs" else x for x in names]
            selected = [c for c in selected if (c in names) == keep]
    WORK.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    lab = Lab(nn, Path(args.page) if args.page else None)
    lab.strict = args.strict
    print(f"Lab {nn} · {lab.slug or '?'} · {rel(lab.page) if lab.page else 'no page'}" + (" · --strict" if args.strict else ""))
    results: dict[str, Result] = {}
    no_stack = nn in NO_STACK_LABS

    def timed(name, fn):
        t0 = time.time()
        try:
            res = fn()
        except Exception as exc:  # a bug in the checker must not look like a pass
            import traceback

            res = Result(name)
            res.fail("", "", f"checker error: {type(exc).__name__}: {exc}")
            res.info.append(traceback.format_exc(limit=3))
        res.seconds = getattr(res, "own_seconds", time.time() - t0)
        results[name] = res.finish()
        st = results[name]
        extra = f"{len(st.failures)} failure(s)" if st.failures else f"{st.count} checked"
        if st.warnings:
            extra += f", {len(st.warnings)} warning(s)"
        if st.status == "SKIP" or (name == "tsc" and not st.failures):
            extra = st.note or extra
        print(f"{st.status:<5} {name:<11} {extra}  ({st.seconds:.1f}s)", flush=True)

    def skipped(name, why):
        results[name] = Result(name, status="SKIP", note=why)
        print(f"SKIP  {name:<11} {why}", flush=True)

    # Order: independent fast checks first; synth before lint and references (output keys).
    pool = futures.ThreadPoolExecutor(max_workers=2)
    tsc_future = None
    if "tsc" in selected and not no_stack:
        tsc_future = pool.submit(check_tsc, lab)
    for name, fn in (("page", lambda: check_page(lab)), ("cli", lambda: check_cli(lab)), ("zsh", lambda: check_zsh(lab))):
        if name in selected:
            timed(name, fn)
    if "synth" in selected:
        if no_stack:
            skipped("synth", f"lab {nn} has no stack")
        else:
            timed("synth", lambda: check_synth(lab))
    if "references" in selected:
        def templates():
            if lab.synth_dirs:
                return lab_templates(lab)
            if no_stack or lab.load_manifest() is None:
                return None
            # synth not selected: synthesize the clean variant just for output keys
            check_synth_clean(lab)
            return lab_templates(lab)
        timed("references", lambda: check_references(lab, templates))
    if "lint" in selected:
        if no_stack:
            skipped("lint", f"lab {nn} has no stack")
        elif "synth" not in selected and not lab.synth_dirs:
            skipped("lint", "needs the synth check")
        else:
            timed("lint", lambda: check_lint(lab))
    for name, fn in (("billing", check_billing), ("params", check_params), ("routes", check_routes)):
        if name in selected:
            if no_stack:
                skipped(name, f"lab {nn} has no stack")
            else:
                timed(name, lambda fn=fn: fn(lab))
    if "python" in selected:
        if no_stack:
            skipped("python", f"lab {nn} has no code")
        else:
            timed("python", lambda: check_python(lab))
    if "tsc" in selected:
        if no_stack:
            skipped("tsc", f"lab {nn} has no stack")
        else:
            timed("tsc", lambda: tsc_future.result())
    pool.shutdown()

    # details
    order = [c for c in CHECKS if c in results]
    any_detail = False
    for name in order:
        res = results[name]
        if res.failures or res.warnings or args.verbose:
            if not any_detail:
                print("\nDetails")
                any_detail = True
            print(f"\n[{name}] {res.status}")
            for i in res.failures:
                print(i.render("FAIL"))
            for i in res.warnings:
                print(i.render("WARN"))
            for i in res.info:
                print(f"  info  {i}")
            if args.verbose:
                for c in res.checked:
                    print(f"  ok    {c}")
        elif res.info:
            pass
    if not args.verbose:
        infos = [(n, i) for n in order for i in results[n].info if not (results[n].failures or results[n].warnings)]
        if infos:
            print("\nInformation")
            for n, i in infos:
                print(f"  {n}: {i}")
    failed = [n for n in order if results[n].status == "FAIL"]
    passed = [n for n in order if results[n].status == "PASS"]
    skipped_n = [n for n in order if results[n].status == "SKIP"]
    warns = sum(len(results[n].warnings) for n in order)
    verdict = "FAIL" if failed else "PASS"
    print(f"\n{verdict}: lab {nn} · {len(passed)} passed, {len(failed)} failed"
          + (f" ({', '.join(failed)})" if failed else "")
          + f", {len(skipped_n)} skipped, {warns} warning(s) · {time.time() - t_start:.1f}s")
    return 1 if failed else 0


def check_synth_clean(lab: Lab):
    manifest = lab.load_manifest()
    if manifest is None:
        return
    out = run_dir(lab) / "clean"
    rc, so, se = run([*npx("cdk"), "synth", "--app", "npx tsx bin/app.ts", "-q", "--output", str(out),
                      "--no-notices", "--no-version-reporting"], cwd=INFRA, timeout=600,
                     env=safe_env({"COURTSIDE_LABS": lab.labid, "AWS_ENDPOINT_URL": BLACKHOLE}, home=_tmp_home()))
    if rc == 0:
        lab.synth_dirs["clean"] = out


if __name__ == "__main__":
    sys.exit(main())
