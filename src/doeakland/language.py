from __future__ import annotations

import json
import math
import os
import re
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VERSION = "0.202"
MAX_STEPS = 100_000
MAX_DEPTH = 64
DIRECT_RUNTIME_TIMEOUT_SECONDS = 30
TOKEN = re.compile(
    r'(?P<space>\s+)|(?P<comment>\#[^\n]*)|'
    r'(?P<string>"(?:\\.|[^"\\])*")|(?P<number>\d+(?:\.\d+)?)|'
    r'(?P<ident>[A-Za-z_][A-Za-z0-9_]*(?:-ru)?)|'
    r'(?P<op>->|==|!=|<=|>=|&&|\|\||[+\-*/%<>=!.,:;(){}\[\]])'
)

class DoeaklandSyntaxError(Exception):
    pass

class DoeaklandRuntimeError(Exception):
    pass

@dataclass(frozen=True)
class Tok:
    kind: str
    value: str
    line: int
    col: int

def lex(text: str) -> list[Tok]:
    out: list[Tok] = []
    pos = 0
    line = col = 1
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            raise DoeaklandSyntaxError(f"DOE001 {line}:{col}: unexpected character {text[pos]!r}")
        raw = m.group(0)
        kind = m.lastgroup or ""
        if kind == "space" and "\n" in raw:
            out.append(Tok("op", ";", line, col))
        elif kind != "comment" and kind != "space":
            out.append(Tok(kind, raw, line, col))
        n = raw.count("\n")
        if n:
            line += n
            col = len(raw) - raw.rfind("\n")
        else:
            col += len(raw)
        pos = m.end()
    out.append(Tok("eof", "", line, col))
    return out

class Parser:
    def __init__(self, text: str):
        self.ts = lex(text)
        self.i = 0

    @property
    def t(self) -> Tok:
        return self.ts[self.i]

    def take(self, value: str | None = None, kind: str | None = None) -> Tok:
        t = self.t
        if value is not None and t.value != value:
            raise DoeaklandSyntaxError(f"DOE002 {t.line}:{t.col}: expected {value!r}, got {t.value!r}")
        if kind is not None and t.kind != kind:
            raise DoeaklandSyntaxError(f"DOE003 {t.line}:{t.col}: expected {kind}, got {t.value!r}")
        self.i += 1
        return t

    def maybe(self, value: str) -> bool:
        if self.t.value == value:
            self.i += 1
            return True
        return False

    def block(self) -> list[tuple]:
        self.take("{")
        body = []
        while self.t.value != "}":
            if self.t.kind == "eof":
                raise DoeaklandSyntaxError(f"DOE004 {self.t.line}:{self.t.col}: unclosed block")
            if self.maybe(";"):
                continue
            body.append(self.stmt())
            self.maybe(";")
        self.take("}")
        return body

    def stmt(self) -> tuple:
        t = self.t
        if self.maybe("ut"):
            self.take("("); e = self.expr(); self.take(")")
            return ("print", e, t.line)
        if self.maybe("let"):
            name = self.take(kind="ident").value
            self.take(":"); typ = self.take(kind="ident").value
            if typ == "arr" and self.maybe("<"):
                element_type = self.take(kind="ident").value
                self.take(">")
                if element_type not in ("num", "str", "bool", "arr", "obj"):
                    raise DoeaklandSyntaxError(f"DOE007 {t.line}:{t.col}: unsupported array element type {element_type}")
                typ = f"arr<{element_type}>"
            self.take("="); return ("let", name, typ, self.expr(), t.line)
        if self.maybe("rit"):
            self.take("("); cond = self.expr(); self.take(")")
            yes = self.block(); self.maybe(";"); no = self.block() if self.maybe("re") else []
            return ("if", cond, yes, no, t.line)
        if self.maybe("riot"):
            name = self.take(kind="ident").value; self.take(":")
            start = self.expr(prec=4); self.take("->"); end = self.expr(prec=4)
            step = self.expr(prec=4) if self.maybe("step") else ("lit", 1)
            return ("range", name, start, end, step, self.block(), t.line)
        if self.maybe("valo"):
            name = self.take(kind="ident").value; self.take("in")
            return ("each", name, self.expr(), self.block(), t.line)
        if self.maybe("fun"):
            name = self.take(kind="ident").value; self.take("(")
            params = []
            if self.t.value != ")":
                while True:
                    pn = self.take(kind="ident").value; self.take(":")
                    pt = self.take(kind="ident").value; params.append((pn, pt))
                    if not self.maybe(","): break
            self.take(")"); self.take("->"); ret = self.take(kind="ident").value
            return ("fun", name, params, ret, self.block(), t.line)
        if self.maybe("ret"):
            return ("return", self.expr(), t.line)
        if self.maybe("imp"):
            path = self.take(kind="string").value
            return ("import", json.loads(path), t.line)
        if self.maybe("run"):
            runtime = self.take(kind="ident").value
            path = self.take(kind="string").value
            return ("run", runtime, json.loads(path), t.line)
        if self.maybe("try"):
            body = self.block(); self.maybe(";"); self.take("err")
            name = self.take(kind="ident").value
            return ("try", body, name, self.block(), t.line)
        if t.kind == "ident" and self.ts[self.i + 1].value == "=":
            name = self.take(kind="ident").value; self.take("=")
            return ("set", name, self.expr(), t.line)
        raise DoeaklandSyntaxError(f"DOE005 {t.line}:{t.col}: unknown statement starting with {t.value!r}")

    PRECEDENCE = {"||":1, "&&":2, "==":3, "!=":3, "<":4, "<=":4, ">":4, ">=":4,
                  "+":5, "-":5, "*":6, "/":6, "%":6}

    def expr(self, prec: int = 0) -> tuple:
        t = self.t
        if self.maybe("!"): left = ("unary", "!", self.expr(7))
        elif self.maybe("-"): left = ("unary", "-", self.expr(7))
        elif self.maybe("("):
            left = self.expr(); self.take(")")
        elif self.maybe("["):
            vals = []
            while self.maybe(";"): pass
            if self.t.value != "]":
                while True:
                    vals.append(self.expr())
                    if not self.maybe(","): break
                    while self.maybe(";"): pass
            while self.maybe(";"): pass
            self.take("]"); left = ("array", vals)
        elif self.maybe("{"):
            pairs = []
            while self.maybe(";"): pass
            if self.t.value != "}":
                while True:
                    key = self.take(kind="ident").value
                    self.take(":")
                    pairs.append((key, self.expr()))
                    if not self.maybe(","): break
                    while self.maybe(";"): pass
            while self.maybe(";"): pass
            self.take("}"); left = ("object", pairs)
        elif t.kind == "number":
            self.take(); left = ("lit", float(t.value) if "." in t.value else int(t.value))
        elif t.kind == "string":
            self.take(); left = ("lit", json.loads(t.value))
        elif t.value in ("true", "false"):
            self.take(); left = ("lit", t.value == "true")
        elif t.kind == "ident":
            self.take(); left = ("var", t.value)
        else:
            raise DoeaklandSyntaxError(f"DOE006 {t.line}:{t.col}: expected expression, got {t.value!r}")
        while True:
            if self.t.value == "(":
                self.take(); args = []
                if self.t.value != ")":
                    while True:
                        args.append(self.expr())
                        if not self.maybe(","): break
                self.take(")"); left = ("call", left, args); continue
            if self.maybe("["):
                idx = self.expr(); self.take("]"); left = ("index", left, idx); continue
            if self.maybe("."):
                key = self.take(kind="ident").value; left = ("member", left, key); continue
            op = self.t.value
            p = self.PRECEDENCE.get(op, -1)
            if p < prec: break
            self.take(); right = self.expr(p + 1); left = ("binary", op, left, right)
        return left

    def parse(self) -> list[tuple]:
        body = []
        while self.t.kind != "eof":
            if self.maybe(";"): continue
            body.append(self.stmt())
            self.maybe(";")
        return body

def _batch_command(target: Path) -> str:
    # Pass a deliberately constructed Windows command line verbatim. Passing
    # an argv list makes subprocess.list2cmdline escape the embedded quotes in
    # a way cmd.exe does not interpret as a quoted path.
    raw_path = str(target)
    if "%" in raw_path:
        raise DoeaklandRuntimeError(
            "DOE125: Batch script paths containing '%' are not supported because cmd.exe expands percent variables."
        )
    return f'cmd.exe /d /v:off /s /c ""{raw_path}""'


class _Return(Exception):
    def __init__(self, value: Any): self.value = value

class Interpreter:
    def __init__(self, root: Path | None = None, output=None):
        self.root = (root or Path.cwd()).resolve()
        self.output = output or print
        self.globals: dict[str, Any] = {}
        self.functions: dict[str, tuple] = {}
        self.steps = 0
        self.depth = 0
        self.loaded: set[Path] = set()
        self._env_types: dict[int, dict[str, str]] = {}

    def tick(self, line: int) -> None:
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise DoeaklandRuntimeError(f"DOE101 {line}: execution step limit exceeded")

    def execute(self, source: str, filename: Path | None = None) -> None:
        file = (filename or (self.root / "main.doe")).resolve()
        self.root = self.root.resolve()
        try:
            self._exec(Parser(source).parse(), self.globals, file)
        except _Return as exc:
            raise DoeaklandRuntimeError("DOE124: ret cannot be used outside a function") from exc

    def _exec(self, body: list[tuple], env: dict[str, Any], file: Path) -> None:
        for s in body:
            self.tick(s[-1] if isinstance(s[-1], int) else 1)
            kind = s[0]
            if kind == "print": self.output(self._eval(s[1], env, file))
            elif kind == "let":
                _, name, typ, expr, line = s; value = self._eval(expr, env, file)
                self._type(value, typ, line); env[name] = value
                self._env_types.setdefault(id(env), {})[name] = typ
            elif kind == "set":
                _, name, expr, line = s
                if name not in env: raise DoeaklandRuntimeError(f"DOE102 {line}: unknown variable {name}")
                value = self._eval(expr, env, file)
                declared_type = self._env_types.get(id(env), {}).get(name)
                if declared_type is not None:
                    self._type(value, declared_type, line)
                env[name] = value
            elif kind == "if":
                condition = self._eval(s[1], env, file)
                if type(condition) is not bool:
                    raise DoeaklandRuntimeError(f"DOE123 {s[-1]}: rit condition must be bool")
                self._exec(s[2] if condition else s[3], env, file)
            elif kind == "range":
                _, name, a, b, step, block, line = s
                start, end, inc = (self._eval(x, env, file) for x in (a,b,step))
                if any(type(x) not in (int,float) for x in (start,end,inc)) or inc == 0:
                    raise DoeaklandRuntimeError(f"DOE103 {line}: range bounds and non-zero step must be numbers")
                for value in self._bounded_range(start, end, inc, line):
                    local = dict(env)
                    local_types = dict(self._env_types.get(id(env), {}))
                    local_types.pop(name, None)  # The range binding shadows any outer declaration.
                    self._env_types[id(local)] = local_types
                    local[name] = value
                    try:
                        self._exec(block, local, file)
                    finally:
                        self._env_types.pop(id(local), None)
            elif kind == "each":
                _, name, seq, block, line = s; value = self._eval(seq, env, file)
                if not isinstance(value, list): raise DoeaklandRuntimeError(f"DOE104 {line}: valo expects an array")
                for item in value:
                    local = dict(env)
                    local_types = dict(self._env_types.get(id(env), {}))
                    local_types.pop(name, None)  # The each binding shadows any outer declaration.
                    self._env_types[id(local)] = local_types
                    local[name] = item
                    try:
                        self._exec(block, local, file)
                    finally:
                        self._env_types.pop(id(local), None)
            elif kind == "fun":
                self.functions[s[1]] = s
            elif kind == "return":
                raise _Return(self._eval(s[1], env, file))
            elif kind == "import":
                target = (file.parent / s[1]).resolve()
                if target != self.root and self.root not in target.parents:
                    raise DoeaklandRuntimeError(f"DOE105 {s[2]}: import escapes project root")
                if target.suffix != ".doe" or not target.is_file():
                    raise DoeaklandRuntimeError(f"DOE106 {s[2]}: import must name an existing .doe file")
                if target not in self.loaded:
                    self.loaded.add(target); self._exec(Parser(target.read_text(encoding="utf-8")).parse(), env, target)
            elif kind == "run":
                self._run(s[1], s[2], file, s[3])
            elif kind == "try":
                try: self._exec(s[1], env, file)
                except (DoeaklandRuntimeError, DoeaklandSyntaxError) as exc:
                    local = dict(env)
                    self._env_types[id(local)] = dict(self._env_types.get(id(env), {}))
                    local[s[2]] = {"code":"DOE100","message":str(exc)}
                    self._env_types[id(local)][s[2]] = "obj"
                    try:
                        self._exec(s[3], local, file)
                    finally:
                        self._env_types.pop(id(local), None)

    def _bounded_range(self, start, end, step, line):
        count = 0; value = start
        epsilon = 1e-12 * max(1.0, abs(float(start)), abs(float(end)))
        while (value <= end + epsilon if step > 0 else value >= end - epsilon):
            if count >= MAX_STEPS: raise DoeaklandRuntimeError(f"DOE107 {line}: riot iteration limit exceeded")
            yield value; value += step; count += 1

    def _type(self, value, typ, line):
        valid = {"num": lambda x: type(x) in (int,float) and math.isfinite(x),
                 "str": lambda x: isinstance(x,str), "bool": lambda x: type(x) is bool,
                 "arr": lambda x: isinstance(x,list), "obj": lambda x: isinstance(x,dict)}
        if typ.startswith("arr<") and typ.endswith(">"):
            element_type = typ[4:-1]
            if not isinstance(value, list):
                raise DoeaklandRuntimeError(f"DOE109 {line}: value does not match {typ}")
            for index, item in enumerate(value):
                try:
                    self._type(item, element_type, line)
                except DoeaklandRuntimeError as exc:
                    raise DoeaklandRuntimeError(
                        f"DOE109 {line}: array element at index {index} does not match {element_type}"
                    ) from exc
            return
        if typ not in valid: raise DoeaklandRuntimeError(f"DOE108 {line}: unsupported type {typ}")
        if not valid[typ](value): raise DoeaklandRuntimeError(f"DOE109 {line}: value does not match {typ}")

    def _eval(self, e: tuple, env: dict[str, Any], file: Path):
        k = e[0]
        if k == "lit": return e[1]
        if k == "var":
            if e[1] not in env: raise DoeaklandRuntimeError(f"DOE110: unknown variable {e[1]}")
            return env[e[1]]
        if k == "array": return [self._eval(x,env,file) for x in e[1]]
        if k == "object": return {key:self._eval(value,env,file) for key,value in e[1]}
        if k == "unary":
            v = self._eval(e[2],env,file)
            return not v if e[1] == "!" and type(v) is bool else -v if e[1] == "-" and type(v) in (int,float) else self._bad("invalid unary operand")
        if k == "binary":
            op = e[1]
            a = self._eval(e[2], env, file)
            if op in ("&&", "||"):
                if type(a) is not bool:
                    raise DoeaklandRuntimeError(f"DOE111: logical operator {op} requires bool operands")
                if op == "&&" and not a:
                    return False
                if op == "||" and a:
                    return True
                b = self._eval(e[3], env, file)
                if type(b) is not bool:
                    raise DoeaklandRuntimeError(f"DOE111: logical operator {op} requires bool operands")
                return b
            b = self._eval(e[3], env, file)
            try:
                if op=="+": return a+b
                if op=="-": return a-b
                if op=="*": return a*b
                if op=="/": return a/b
                if op=="%": return a%b
                if op=="==": return a==b
                if op=="!=": return a!=b
                if op=="<": return a<b
                if op=="<=": return a<=b
                if op==">": return a>b
                if op==">=": return a>=b
            except (TypeError,ValueError,ZeroDivisionError) as exc:
                raise DoeaklandRuntimeError(f"DOE111: invalid operation {op}: {exc}") from exc
        if k == "index":
            obj=self._eval(e[1],env,file); idx=self._eval(e[2],env,file)
            try: return obj[idx]
            except (IndexError,KeyError,TypeError) as exc: raise DoeaklandRuntimeError(f"DOE112: invalid index: {exc}") from exc
        if k == "member":
            obj=self._eval(e[1],env,file)
            if isinstance(obj,dict) and e[2] in obj: return obj[e[2]]
            if isinstance(obj,dict) and e[2] in ("code","message"): return obj[e[2]]
            raise DoeaklandRuntimeError(f"DOE113: missing object member {e[2]}")
        if k == "call":
            callee=e[1]; args=[self._eval(x,env,file) for x in e[2]]
            if callee[0] != "var": raise DoeaklandRuntimeError("DOE114: only named functions can be called")
            name=callee[1]
            if name not in self.functions: raise DoeaklandRuntimeError(f"DOE115: unknown function {name}")
            if self.depth >= MAX_DEPTH: raise DoeaklandRuntimeError("DOE116: function call depth exceeded")
            fn=self.functions[name]
            if len(args)!=len(fn[2]): raise DoeaklandRuntimeError(f"DOE117: {name} expects {len(fn[2])} arguments")
            local={}
            local_types = {}
            # Validate every argument before registering environment metadata. If
            # validation fails, no id-keyed entry is left behind for a dead scope.
            for (pn,pt),v in zip(fn[2],args):
                self._type(v,pt,fn[-1]); local[pn]=v
                local_types[pn] = pt
            self._env_types[id(local)] = local_types
            self.depth+=1
            try:
                try: self._exec(fn[4],local,file)
                except _Return as ret: result=ret.value
                else: result=None
            finally:
                self.depth-=1
                self._env_types.pop(id(local), None)
            self._type(result,fn[3],fn[-1]); return result
        return None

    def _run(self, runtime: str, path: str, file: Path, line: int) -> None:
        target=(file.parent/path).resolve()
        if self.root not in target.parents or not target.is_file():
            raise DoeaklandRuntimeError(f"DOE118 {line}: runtime script must be an existing file inside the project root")
        suffix=target.suffix.lower()
        if runtime=="python" and suffix==".py": cmd=["python" if __import__("os").name=="nt" else "python3",str(target)]
        elif runtime=="batch" and suffix in (".bat",".cmd") and __import__("os").name=="nt": cmd=_batch_command(target)
        elif runtime=="powershell" and suffix==".ps1":
            import shutil
            host=shutil.which("pwsh") or shutil.which("powershell")
            if not host: raise DoeaklandRuntimeError("DOE119: PowerShell host is not installed")
            cmd=[host,"-NoProfile","-File",str(target)]
        else: raise DoeaklandRuntimeError(f"DOE120 {line}: runtime and file extension/platform do not match")
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        try:
            process = subprocess.Popen(
                cmd,
                cwd=self.root,
                creationflags=creationflags,
                start_new_session=(os.name != "nt"),
            )
        except OSError as exc:
            raise DoeaklandRuntimeError(f"DOE119 {line}: could not start {runtime} runtime: {exc}") from exc

        try:
            return_code = process.wait(timeout=DIRECT_RUNTIME_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as exc:
            _terminate_process_tree(process)
            raise DoeaklandRuntimeError(
                f"DOE121 {line}: direct runtime exceeded {DIRECT_RUNTIME_TIMEOUT_SECONDS} seconds; its process tree was terminated"
            ) from exc

        if return_code:
            raise DoeaklandRuntimeError(f"DOE122 {line}: external runtime exited with {return_code}")


def _terminate_process_tree(process: subprocess.Popen) -> None:
    """Terminate the child process group created for a direct runtime invocation."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(process.pid, getattr(signal, "SIGKILL", signal.SIGTERM))
        except ProcessLookupError:
            pass
        except OSError:
            pass

    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass

    @staticmethod
    def _bad(message): raise DoeaklandRuntimeError(message)

def run_file(path: Path) -> None:
    path=path.resolve(strict=True)
    if path.suffix.lower() != ".doe": raise DoeaklandSyntaxError("Doeakland source files must use the .doe extension")
    Interpreter(root=path.parent).execute(path.read_text(encoding="utf-8"), filename=path)
