"""A small Silk-to-C translator, written from scratch for this experiment.

It exists because the official Silk toolchain host was unreachable from the measurement
container. It covers only the subset guillotine-silk uses, and it is NOT the Silk compiler: it
checks nothing about ownership, and timings of its output are timings of Clang on translated
source. usage: silkc.py OUT.c SRC_DIR ROOT.silk [--tests]
"""
import ast
import re
import sys
from pathlib import Path

TOKEN = re.compile(r"""(?P<ws>[ \t\r]+)|(?P<nl>\n)|(?P<com>//[^\n]*)|(?P<num>0x[0-9a-fA-F_]+|\d[\d_]*)
|(?P<str>"(?:\\.|[^"\\])*")|(?P<id>@?[A-Za-z_][A-Za-z_0-9]*)
|(?P<op>=>|->|==|!=|<=|>=|&&|\|\||<<|>>|[-+*/%&|^~!<>=(){}\[\],.:?'])""", re.X)
INT = {"u8": "uint8_t", "u16": "uint16_t", "u32": "uint32_t", "u64": "uint64_t", "usize": "size_t",
       "i8": "int8_t", "i16": "int16_t", "i32": "int32_t", "i64": "int64_t", "isize": "ptrdiff_t",
       "u128": "unsigned __int128", "bool": "bool", "void": "void"}
# Rust-like: bitwise operators bind tighter than comparisons.
PREC = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4, "|": 5, "^": 6, "&": 7,
        "<<": 8, ">>": 8, "+": 9, "-": 9, "*": 10, "/": 10, "%": 10}
SLICE = ("slice", "u8")
GENERIC = {"mr", "nn", "make", "manyOf", "oneOf", "bytesOf", "sizeOf"}


def lex(text, name):
    out, at, nl, line = [], 0, True, 1
    while at < len(text):
        m = TOKEN.match(text, at)
        if not m:
            raise SyntaxError(f"{name}:{line}: {text[at:at + 20]!r}")
        k, at = m.lastgroup, m.end()
        if k == "nl":
            nl, line = True, line + 1
        elif k not in ("ws", "com"):
            out.append((k, m.group(), nl, line))
            nl = False
    return out + [("eof", "", True, line)]


def ptr(t): return ("ptr", t)
def isptr(t): return isinstance(t, tuple) and t[0] == "ptr"
def isarr(t): return isinstance(t, tuple) and t[0] == "arr"
def isslice(t): return isinstance(t, tuple) and t[0] == "slice"


class Module:
    def __init__(self, name, text, prog):
        self.name, self.t, self.i, self.prog = name, lex(text, name), 0, prog
        self.names, self.mods, self.decls = {}, set(), []

    # --- tokens
    def pk(self, k=0): return self.t[self.i + k][1]
    def eat(self, s):
        if self.pk() != s or self.t[self.i][0] == "str":
            self.err(f"expected {s}")
        self.i += 1
    def opt(self, s):
        if self.pk() == s and self.t[self.i][0] != "str":
            self.i += 1
            return True
        return False
    def ident(self):
        k, s, *_ = self.t[self.i]
        if k != "id":
            self.err("expected identifier")
        self.i += 1
        return s
    def err(self, m):
        k, s, _, line = self.t[self.i]
        raise SyntaxError(f"{self.name}:{line}: {m}, found {s!r}")

    # --- types: a primitive name, ("st", mod, name), ("ptr", T), ("arr", n, T), ("slice", T)
    def type(self):
        if self.opt("*") or self.opt("&"):
            if self.opt("'"):
                self.ident()
            if self.pk() in ("const", "mut"):
                self.i += 1
            return ptr(self.type())
        if self.opt("["):
            if self.opt("]"):
                self.opt("const")
                return ("slice", self.type())
            n = int(self.pk(), 0)
            self.i += 1
            self.eat("]")
            return ("arr", n, self.type())
        s = self.ident()
        if s in INT:
            return s
        if self.opt("."):
            return ("st", s, self.ident())
        return ("name", self.name, s)

    # --- declarations
    def parse(self):
        while self.t[self.i][0] != "eof":
            pub = self.opt("pub")
            inline = ext = False
            if self.opt("import"):
                mod = self.ident()
                self.mods.add(mod)
                if self.opt("{"):
                    self.mods.discard(mod)
                    while not self.opt("}"):
                        self.names[self.ident()] = mod
                        self.opt(",")
                self.prog.load(mod)
                continue
            if self.opt("extern"):
                ext = True
            if self.opt("inline"):
                inline = True
            if self.pk() == "const" and self.pk(1) == "fn":
                self.i += 1
            if self.opt("fn"):
                self.fn(ext, inline)
            elif self.opt("struct"):
                name = self.ident()
                self.eat("{")
                fields = []
                while not self.opt("}"):
                    self.opt("pub")
                    f = self.ident()
                    self.eat(":")
                    fields.append((f, self.type()))
                    self.opt(",")
                self.prog.structs[self.name, name] = fields
            elif self.pk() in ("const", "static"):
                kind = self.pk()
                self.i += 1
                name = self.ident()
                self.eat(":")
                ty = self.type()
                start = None
                if self.opt("="):
                    start = self.expr(ty)
                self.prog.globals[self.name, name] = (kind, ty, start, self)
            elif self.opt("test"):
                name = ast.literal_eval(self.pk())
                self.i += 1
                self.prog.tests.append((self.name, name))
                f = {"name": "test__" + name, "mod": self, "params": [], "ret": "void", "ext": False,
                     "inline": False, "body": self.block()}
                self.prog.fns[self.name, f["name"]] = f
            else:
                self.err("expected declaration")

    def fn(self, ext, inline):
        name = self.ident()
        if self.name == "base" and name in GENERIC:
            while self.pk() != "{":
                self.i += 1
            depth = 0
            while True:
                depth += {"{": 1, "}": -1}.get(self.pk(), 0)
                self.i += 1
                if not depth:
                    return
        self.eat("(")
        params = []
        while not self.opt(")"):
            p = self.ident()
            self.eat(":")
            params.append((p, self.type()))
            self.opt(",")
        self.eat("->")
        ret = self.type()
        old = self.prog.fns.get((self.name, name))
        f = old or {"name": name, "mod": self, "params": params, "ret": ret, "ext": ext, "inline": inline, "body": None}
        f["params"] = params
        self.prog.fns[self.name, name] = f
        if not ext and self.pk() == "{":
            f["body"] = self.block()

    # --- statements
    def block(self):
        self.eat("{")
        out = []
        while not self.opt("}"):
            out.append(self.stmt())
        return ("block", out)

    def stmt(self):
        s, line = self.pk(), self.t[self.i][3]
        if s == "{":
            return self.block()
        if s == "unsafe" and self.pk(1) == "{":
            self.i += 1
            return self.block()
        if self.opt("var"):
            name, ty, start = self.ident(), None, None
            if self.opt(":"):
                ty = self.type()
            self.eat("=")
            return ("var", name, ty, self.expr(ty))
        if self.opt("return"):
            if self.t[self.i][2] or self.pk() == "}":
                return ("ret", None)
            return ("ret", self.expr())
        if self.opt("if"):
            c = self.paren()
            a = self.block()
            b = None
            if self.opt("else"):
                b = self.stmt() if self.pk() == "if" else self.block()
            return ("if", c, a, b)
        if self.opt("while"):
            return ("while", self.paren(), self.block())
        if self.opt("break"):
            return ("break",)
        if self.opt("continue"):
            return ("continue",)
        if s == "match":
            return self.match(True)
        if s == "_" and self.pk(1) == "=":
            self.i += 2
            return ("expr", self.expr())
        e = self.expr()
        if self.opt("="):
            return ("set", e, self.expr())
        return ("expr", e)

    def paren(self):
        self.eat("(")
        e = self.inner()
        self.eat(")")
        return e

    def match(self, statement):
        self.eat("match")
        x = self.expr(nostruct=True)
        self.eat("{")
        arms = []
        while not self.opt("}"):
            pats = []
            while True:
                pats.append(self.pk())
                self.i += 1
                if not self.opt("|"):
                    break
            self.eat("=>")
            if statement:
                body = self.block()
            else:
                body = self.expr()
            self.opt(",")
            arms.append((pats, body))
        return ("match", x, arms)

    # --- expressions. Outside brackets an operator on a new line starts a new statement.
    depth = 0
    def inner(self, **k):
        self.depth += 1
        e = self.expr(**k)
        self.depth -= 1
        return e

    def expr(self, ty=None, nostruct=False):
        if self.pk() == "{":
            return self.inits(None)
        old, self.nostruct = getattr(self, "nostruct", False), nostruct
        e = self.binary(0)
        if self.cont("?"):
            self.i += 1
            a = self.inner()
            self.eat(":")
            e = ("cond", e, a, self.expr(nostruct=nostruct))
        self.nostruct = old
        return e

    def cont(self, s=None):
        k, t, nl, _ = self.t[self.i]
        return k == "op" and (s is None or t == s) and (not nl or self.depth > 0)

    def binary(self, least):
        a = self.unary()
        while self.cont() and PREC.get(self.pk(), 0) > least:
            op = self.pk()
            self.i += 1
            a = ("bin", op, a, self.binary(PREC[op]))
        return a

    def unary(self):
        for op in ("!", "~", "-", "*"):
            if self.opt(op):
                return ("un", op, self.unary())
        if self.opt("&"):
            self.opt("mut")
            return ("addr", self.unary())
        return self.post(self.atom())

    def post(self, e):
        while True:
            if self.cont("."):
                self.i += 1
                e = ("field", e, self.ident())
            elif self.cont("["):
                self.i += 1
                x = self.inner()
                self.eat("]")
                e = ("index", e, x)
            elif self.cont("("):
                e = ("call", e, self.args(), None)
            elif (self.cont("<") and e[0] in ("id", "field") and e[-1] in GENERIC):
                self.i += 1
                t = self.type()
                self.eat(">")
                e = ("call", e, self.args(), t)
            elif self.pk() == "{" and not self.nostruct and (
                    e[0] == "id" and e[1][0].isupper() or e[0] == "field" and e[1][0] == "id" and e[2][0].isupper()) \
                    and (self.pk(1) in (".", "}")):
                t = ("name", self.name, e[1]) if e[0] == "id" else ("st", e[1][1], e[2])
                e = self.inits(t)
            else:
                return e

    def args(self):
        self.eat("(")
        out = []
        old, self.nostruct = getattr(self, "nostruct", False), False
        while not self.opt(")"):
            out.append(self.inner())
            self.opt(",")
        self.nostruct = old
        return out

    def inits(self, t):
        self.eat("{")
        out = []
        while not self.opt("}"):
            name = None
            if self.opt("."):
                name = self.ident()
                self.eat("=")
            out.append((name, self.inner()))
            self.opt(",")
        return ("init", t, out)

    def atom(self):
        k, s, *_ = self.t[self.i]
        if k == "num":
            self.i += 1
            return ("num", int(s, 0))
        if k == "str":
            self.i += 1
            return ("str", s)
        if s == "(":
            self.i += 1
            old, self.nostruct = getattr(self, "nostruct", False), False
            e = self.inner()
            self.nostruct = old
            self.eat(")")
            return ("group", e)
        if s == "unsafe":
            self.i += 1
            self.eat("{")
            e = self.inner()
            self.eat("}")
            return ("group", e)
        if s == "match":
            return self.match(False)
        if s == "@cast":
            self.i += 1
            self.eat("<")
            t = self.type()
            self.eat(">")
            return ("cast", t, self.args()[0])
        if k == "id":
            self.i += 1
            return ("id", s)
        self.err("expected expression")


class Program:
    def __init__(self, src):
        self.src, self.mods, self.structs, self.globals, self.fns = src, {}, {}, {}, {}
        self.tests, self.tmp, self.done, self.order, self.arrs = [], 0, set(), [], {}

    def load(self, name):
        if name in self.mods:
            return
        paths = [d / (name + ".silk") for d in self.src]
        path = next(p for p in paths if p.exists())
        self.mods[name] = m = Module(name, path.read_text(), self)
        m.parse()

    # --- types
    def res(self, t):
        if not isinstance(t, tuple):
            return t
        if t[0] == "name":
            m = self.mods[t[1]]
            return ("st", t[1] if (t[1], t[2]) in self.structs else m.names[t[2]], t[2])
        if t[0] == "ptr":
            return ptr(self.res(t[1]))
        if t[0] == "arr":
            return ("arr", t[1], self.res(t[2]))
        if t[0] == "slice":
            return ("slice", self.res(t[1]))
        return t

    def c(self, t):
        t = self.res(t)
        if isinstance(t, str):
            return INT[t]
        if t[0] == "st":
            return f"struct {t[1]}__{t[2]}"
        if t[0] == "ptr":
            return self.c(t[1]) + " *"
        if t[0] == "slice":
            return "struct Slice"
        key = f"Arr{t[1]}_" + re.sub(r"\W+", "_", self.c(t[2]))
        self.arrs[key] = t
        return "struct " + key

    def define(self, t):
        t = self.res(t)
        if isarr(t):
            self.define(t[2])
            name = self.c(t)
            if name not in self.done:
                self.done.add(name)
                self.order.append(f"{name} {{ {self.c(t[2])} v[{t[1]}]; }};")
        elif isinstance(t, tuple) and t[0] == "st":
            name = self.c(t)
            if name not in self.done:
                self.done.add(name)
                fs = self.structs[t[1], t[2]]
                for _, f in fs:
                    self.define(f)
                self.order.append(name + " { " + " ".join(f"{self.c(ft)} {n};" for n, ft in fs) + " };")

    def emit(self, root, tests):
        self.load(root)
        body, protos, inits = [], [], []
        for mod, name in self.structs:
            self.define(("st", mod, name))
        for (mod, name), (kind, ty, start, m) in self.globals.items():
            cn = f"{mod}__{name}"
            f = Fn(self, m, None)
            simple = start is None or start[0] in ("num",)
            self.define(ty)
            if simple:
                q = "static const " if kind == "const" else "static "
                body.append(f"{q}{self.c(ty)} {cn}" + (f" = {start[1]:#x}" if start else "") + ";")
            else:
                body.append(f"static {self.c(ty)} {cn};")
                inits.append((cn, ty, start, m))
        for (mod, name), f in self.fns.items():
            if name == "strlen":
                continue  # <string.h> declares it
            mono = f["params"] and f["params"][0] == ("observed", "bool")
            for t in [f["ret"]] + [p[1] for p in f["params"]]:
                self.define(t)
            for value in ((0, 1) if mono else (None,)):
                head, text = Fn(self, f["mod"], f, value).emit()
                protos.append(head + ";")
                if text:
                    body.append(text)
        late = "\n".join(
            f"  {cn} = {Fn(self, m, None).coerce(start, ty)};" for cn, ty, start, m in inits)
        # Types discovered while emitting bodies.
        for t in list(self.arrs.values()):
            self.define(t)
        out = ["#include <stdint.h>", "#include <stddef.h>", "#include <stdbool.h>", "#include <string.h>",
               "struct Slice { const void *ptr; size_t len; };"]
        out += self.order + protos + body
        out.append("__attribute__((constructor)) static void init_constants(void) {\n" + late + "\n}")
        if tests:
            out.append("int puts(const char *);\nint main(void) {")
            for module, t in self.tests:
                out.append(f'  {module}__test__{t}(); puts("ok {t}");')
            out.append("  return 0;\n}")
        else:
            out.append(f"int main(void) {{ return {root}__main(); }}")
        return "\n".join(out) + "\n"


class Fn:
    def __init__(self, prog, mod, f, value=None):
        self.p, self.m, self.f, self.value = prog, mod, f, value
        self.scopes, self.loops = [{}], []

    def fresh(self, s):
        self.p.tmp += 1
        return f"{s}_{self.p.tmp}"

    def emit(self):
        f, p = self.f, self.p
        params = f["params"][1:] if self.value is not None else f["params"]
        names = []
        for n, t in params:
            self.scopes[0][n] = (n + "_p", p.res(t))
            names.append(f"{p.c(t)} {n}_p")
        name = f["name"] if f["ext"] else f"{f['mod'].name}__{f['name']}"
        if self.value is not None:
            name += f"__{self.value}"
        q = "extern " if f["ext"] else "static inline __attribute__((always_inline)) " if f["inline"] else "static "
        head = f"{q}{p.c(f['ret'])} {name}({', '.join(names) or 'void'})"
        self.ret = p.res(f["ret"])
        return head, (head + " " + self.stmt(f["body"]) if f["body"] else "")

    def find(self, n):
        for s in reversed(self.scopes):
            if n in s:
                return s[n]

    # --- names
    def global_(self, mod, n):
        """('fn', f) or ('var', cname, type), following one import."""
        for m in (mod, self.p.mods[mod].names.get(n) if mod in self.p.mods else None):
            if m and (m, n) in self.p.fns:
                return ("fn", self.p.fns[m, n])
            if m and (m, n) in self.p.globals:
                return ("var", f"{m}__{n}", self.p.res(self.p.globals[m, n][1]))
        return None

    # --- expressions return (C text, type). A bare literal has type None.
    def ex(self, e, want=None):
        k = e[0]
        if k == "num":
            v = e[1]
            return (str(v) if v < 1 << 31 else f"{v:#x}ull"), None
        if k == "group":
            s, t = self.ex(e[1], want)
            return f"({s})", t
        if k == "str":
            raw = e[1][1:-1].encode().decode("unicode_escape").encode("latin1")
            text = "".join(f"\\{b:03o}" for b in raw)
            return f'((struct Slice){{ "{text}", {len(raw)} }})', SLICE
        if k == "id":
            n = e[1]
            if n in ("true", "false"):
                return n, "bool"
            if n == "observed" and self.value is not None:
                return str(self.value), "bool"
            v = self.find(n)
            if v:
                return v
            g = self.global_(self.m.name, n)
            if not g or g[0] != "var":
                raise NameError(f"{self.m.name}: {n}")
            return g[1], g[2]
        if k == "cast":
            s, t = self.ex(e[2])
            if isarr(t):
                s += ".v"
            return f"(({self.p.c(e[1])})({s}))", self.p.res(e[1])
        if k == "addr":
            s, t = self.ex(e[1])
            return f"(&{s})", ptr(t)
        if k == "un":
            s, t = self.ex(e[2], want)
            if e[1] == "*":
                return f"(*{s})", t[1]
            if e[1] == "!":
                return f"(!{s})", "bool"
            if t in ("u8", "u16") and e[1] in ("~", "-"):
                return f"(({self.p.c(t)})({e[1]}{s}))", t
            return f"({e[1]}{s})", t
        if k == "bin":
            op = e[1]
            a, ta = self.ex(e[2])
            b, tb = self.ex(e[3])
            if isarr(ta):
                a, ta = a + ".v", ptr(ta[2])
            t = ta if op in ("<<", ">>") else ta or tb
            if op in ("==", "!=", "<", ">", "<=", ">=", "&&", "||"):
                t = "bool"
            elif t in ("u8", "u16", "u32", "u64", "usize") and op in ("+", "-", "*", "<<"):
                # C promotes narrow operands; Silk keeps the operand type.
                return f"(({self.p.c(t)})({a} {op} {b}))", t
            return f"({a} {op} {b})", t
        if k == "cond":
            c, _ = self.ex(e[1])
            a, ta = self.ex(e[2], want)
            b, tb = self.ex(e[3], want)
            t = ta or tb or want
            return f"({c} ? {a} : {b})", t
        if k == "field":
            if e[1][0] == "id" and not self.find(e[1][1]) and e[1][1] in self.p.mods:
                g = self.global_(e[1][1], e[2])
                if g and g[0] == "var":
                    return g[1], g[2]
                raise NameError(f"{self.m.name}: {e[1][1]}.{e[2]}")
            s, t = self.ex(e[1])
            if isslice(t):
                return (f"((const {self.p.c(t[1])} *){s}.ptr)", ptr(t[1])) if e[2] == "ptr" else (f"{s}.len", "usize")
            dot = "."
            if isptr(t):
                dot, t = "->", t[1]
            ft = dict(self.p.structs[t[1], t[2]])[e[2]]
            return f"{s}{dot}{e[2]}", self.p.res(ft)
        if k == "index":
            s, t = self.ex(e[1])
            i, _ = self.ex(e[2])
            if isslice(t):
                return f"((const {self.p.c(t[1])} *){s}.ptr)[{i}]", t[1]
            if isptr(t) and isarr(t[1]):
                return f"{s}->v[{i}]", t[1][2]
            if isarr(t):
                return f"{s}.v[{i}]", t[2]
            raise TypeError(f"{self.m.name}: index of {t}")
        if k == "init":
            t = self.p.res(e[1]) if e[1] else want
            if isarr(t):
                self.p.c(t)
                xs = ", ".join(self.coerce(x, t[2]) for _, x in e[2])
                return f"(({self.p.c(t)}){{ {{ {xs or '0'} }} }})", t
            fs = dict(self.p.structs[t[1], t[2]])
            xs = ", ".join(f".{n} = {self.coerce(x, self.p.res(fs[n]))}" for n, x in e[2])
            return f"(({self.p.c(t)}){{ {xs} }})", t
        if k == "match":
            x, _ = self.ex(e[1])
            arms = [(p, *self.ex(b, want)) for p, b in e[2]]
            t = next((a[2] for a in arms if a[2]), None) or want or "i32"
            r = self.fresh("m")
            text = "".join(self.label(p) + f" {r} = {s}; break; " for p, s, _ in arms)
            return f"({{ {self.p.c(t)} {r}; switch ({x}) {{ {text} }} {r}; }})", t
        if k == "call":
            return self.call(e)
        raise TypeError(k)

    def label(self, pats):
        return "".join("default:" if p == "_" else f"case {p}:" for p in pats)

    def call(self, e):
        fn, args, targ = e[1], e[2], e[3]
        name = fn[-1]
        if name in GENERIC:
            if name == "mr":
                s, t = self.ex(args[0])
                return f"(*{s})", t[1]
            if name == "nn":
                return self.ex(args[0])
            if name == "sizeOf":
                self.p.define(targ)
                return f"sizeof({self.p.c(targ)})", "usize"
            if name == "make":
                self.p.define(targ)
                return f"(({self.p.c(targ)} *)h_alloc(sizeof({self.p.c(targ)})))", self.p.res(ptr(targ))
            s, t = self.ex(args[0])
            if isarr(t):
                s += ".v"
            if name == "bytesOf":
                return f"((uint8_t *){s})", ptr("u8")
            return f"(({self.p.c(targ)} *){s})", self.p.res(ptr(targ))
        if name[0] == "@":
            xs = []
            for a in args:
                s, t = self.ex(a)
                xs.append(s + ".v" if isarr(t) else s)
            cn, t = {"@bswap": ("__builtin_bswap64", "u64"), "@clz": ("__builtin_clzll", "i32"),
                     "@memcpy": ("memcpy", ptr("u8")), "@memset": ("memset", ptr("u8"))}[name]
            return f"{cn}({', '.join(xs)})", t
        mod = fn[1][1] if fn[0] == "field" else self.m.name
        g = self.global_(mod, name)
        if not g or g[0] != "fn":
            raise NameError(f"{self.m.name}: call {mod}.{name}")
        f = g[1]
        params = f["params"]
        cn = f["name"] if f["ext"] else f"{f['mod'].name}__{f['name']}"
        if params and params[0] == ("observed", "bool"):
            cn += "__" + {"0": "0", "1": "1", "false": "0", "true": "1"}[self.ex(args[0])[0]]
            params, args = params[1:], args[1:]
        assert len(params) == len(args), (self.m.name, cn)
        xs = [self.coerce(a, self.p.res(t)) for a, (_, t) in zip(args, params)]
        return f"{cn}({', '.join(xs)})", self.p.res(f["ret"])

    def coerce(self, e, want):
        want = self.p.res(want)
        s, t = self.ex(e, want)
        if isarr(t) and isslice(want):
            return f"((struct Slice){{ {s}.v, {t[1]} }})"
        if isarr(t) and isptr(want):
            return f"{s}.v"
        return s

    # --- statements
    def stmt(self, s):
        k = s[0]
        if k == "block":
            self.scopes.append({})
            text = "{\n" + "".join(self.stmt(x) + "\n" for x in s[1]) + "}"
            self.scopes.pop()
            return text
        if k == "var":
            want = self.p.res(s[2]) if s[2] else None
            x, t = self.ex(s[3], want)
            if want:
                x = self.coerce(s[3], want)
            t = want or t or "i32"
            n = self.fresh(s[1])
            self.scopes[-1][s[1]] = (n, t)
            self.p.define(t)
            return f"{self.p.c(t)} {n} = {x};"
        if k == "ret":
            return "return;" if s[1] is None else f"return {self.coerce(s[1], self.ret)};"
        if k == "if":
            t = f"if ({self.ex(s[1])[0]}) {self.stmt(s[2])}"
            return t + (f" else {self.stmt(s[3])}" if s[3] else "")
        if k == "while":
            end = self.fresh("end")
            self.loops.append(end)
            t = f"while ({self.ex(s[1])[0]}) {self.stmt(s[2])}\n{end}: __attribute__((unused));"
            self.loops.pop()
            return t
        if k == "break":
            return f"goto {self.loops[-1]};"
        if k == "continue":
            return "continue;"
        if k == "match":
            arms = "\n".join(f"{self.label(p)} {self.stmt(b)} break;" for p, b in s[2])
            return f"switch ({self.ex(s[1])[0]}) {{\n{arms}\n}}"
        if k == "set":
            a, t = self.ex(s[1])
            return f"{a} = {self.coerce(s[2], t)};"
        return f"(void)({self.ex(s[1])[0]});"


if __name__ == "__main__":
    out, src, root, *rest = sys.argv[1:]
    prog = Program([Path(d) for d in src.split(":")])
    Path(out).write_text(prog.emit(root, "--tests" in rest))
