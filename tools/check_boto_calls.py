#!/usr/bin/env python3
"""Static check that boto3 calls name real operations and real parameters.

    python tools/check_boto_calls.py tools/lab05.py src/lab05/ [-v]

It reads the Python source (nothing is imported or executed) and, using the
service models of the installed botocore, checks every call it can tie to a
boto3 client or resource:

- the method exists on that service's client (operations, plus methods that
  boto3/botocore inject such as ``upload_file`` or ``generate_presigned_url``);
- ``get_paginator("x")`` / ``get_waiter("x")`` name a real paginator or waiter;
- every literal keyword is a member of the operation's input shape;
- when the call passes only literal keywords (no ``**kwargs``), every required
  member is present (idempotency tokens and members botocore fills in itself
  are not required);
- client operations are called with keywords only.

How a client is recognised, within one module:

- ``x = <anything>.client("svc", ...)`` or ``x = client("svc")`` (``from boto3
  import client``), where ``"svc"`` is a real service name;
- ``self.x = ...`` of the same form, anywhere in a class, used as ``self.x``;
- a function in the same module, or in a sibling module imported with
  ``import m`` / ``from m import f``, whose ``return`` is ``<...>.client(<its
  first parameter>)`` or ``.client("svc")``; calls of it resolve the same way;
- the same three for ``.resource("svc")``, then ``r.Table(...)``, ``r.Bucket(...)``
  and other sub-resources; resource actions are checked against the action's
  request model (parameters filled from identifiers are not expected).

A name assigned anything else anywhere in the same scope is ambiguous and is
skipped. Anything that cannot be resolved is skipped silently: this tool never
guesses, because a false alarm costs more than a missed check.

Exit status: 0 when no problems are found, 1 otherwise, 2 on usage errors.
"""
from __future__ import annotations

import argparse
import ast
import functools
import sys
from dataclasses import dataclass
from pathlib import Path

REGION = "us-west-2"

# Keywords botocore adds through its own handlers, accepted although they are not
# in the operation's input shape.
INJECTED_KWARGS = {
    ("rds", "*"): {"SourceRegion"},
    ("neptune", "*"): {"SourceRegion"},
    ("docdb", "*"): {"SourceRegion"},
    ("ec2", "CopySnapshot"): {"PresignedUrl", "DestinationRegion"},
}
# Required members that botocore fills in when they are missing.
AUTO_FILLED_REQUIRED = {
    ("glacier", "*"): {"accountId"},
}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    text: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}\n    {self.text}"


# --------------------------------------------------------------------------- models

@functools.lru_cache(maxsize=None)
def _session():
    import boto3

    return boto3.session.Session(
        aws_access_key_id="AKIDEXAMPLE", aws_secret_access_key="offline-check-only", region_name=REGION
    )


@functools.lru_cache(maxsize=None)
def available_services() -> frozenset:
    return frozenset(_session().get_available_services())


@functools.lru_cache(maxsize=None)
def available_resources() -> frozenset:
    return frozenset(_session().get_available_resources())


@functools.lru_cache(maxsize=None)
def client_for(service: str):
    """A real client object (creating one makes no network call)."""
    return _session().client(service, region_name=REGION)


@functools.lru_cache(maxsize=None)
def resource_for(service: str):
    return _session().resource(service, region_name=REGION)


def _filtered(table: dict, service: str, op: str) -> set:
    return set(table.get((service, "*"), set())) | set(table.get((service, op), set()))


def check_operation_kwargs(service: str, op_name: str, keywords: list, has_star: bool,
                           skip_members: frozenset = frozenset(), extra_allowed: frozenset = frozenset()):
    """Return a list of problem messages for a call of ``op_name`` with these keywords."""
    model = client_for(service).meta.service_model.operation_model(op_name)
    shape = model.input_shape
    members = set(shape.members) if shape is not None else set()
    allowed = members | _filtered(INJECTED_KWARGS, service, op_name) | set(extra_allowed)
    problems = []
    for kw in keywords:
        if kw not in allowed:
            close = [m for m in members if m.lower() == kw.lower()]
            hint = f" (did you mean {close[0]}?)" if close else ""
            problems.append(f"{service}.{op_name} has no parameter {kw!r}{hint}")
    if not has_star and shape is not None:
        auto = _filtered(AUTO_FILLED_REQUIRED, service, op_name)
        for req in shape.required_members:
            if req in keywords or req in skip_members or req in auto:
                continue
            if shape.members[req].metadata.get("idempotencyToken"):
                continue
            problems.append(f"{service}.{op_name} is missing required parameter {req!r}")
    return problems


# --------------------------------------------------------------------------- resolution

@dataclass(frozen=True)
class Kind:
    """What a name refers to."""
    what: str            # client | resource | subresource | paginator | waiter | client_factory | resource_factory
    service: str = ""
    detail: str = ""     # operation (paginator), waiter name, or sub-resource name


def _str_arg(call: ast.Call, pos: int, kw: str):
    if len(call.args) > pos and isinstance(call.args[pos], ast.Constant) and isinstance(call.args[pos].value, str):
        return call.args[pos].value
    for k in call.keywords:
        if k.arg == kw and isinstance(k.value, ast.Constant) and isinstance(k.value.value, str):
            return k.value.value
    return None


class ModuleInfo:
    """Factories (helper functions returning clients) found in one module."""

    def __init__(self, tree: ast.Module):
        self.factories: dict[str, Kind] = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = self._factory_kind(node)
                if kind:
                    self.factories[node.name] = kind

    @staticmethod
    def _factory_kind(fn) -> Kind | None:
        params = [a.arg for a in fn.args.args]
        returns = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and n.value is not None]
        if len(returns) != 1 or not isinstance(returns[0].value, ast.Call):
            return None
        call = returns[0].value
        name = _callee_name(call)
        if name not in ("client", "resource"):
            return None
        literal = _str_arg(call, 0, "service_name")
        if literal is not None:
            return Kind(name, literal) if literal in available_services() else None
        first = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == "service_name"), None)
        if isinstance(first, ast.Name) and params and first.id == params[0]:
            return Kind(name + "_factory")
        return None


def _callee_name(call: ast.Call):
    f = call.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return None


class Scanner:
    def __init__(self, path: Path, source: str, verbose: bool = False):
        self.path = path
        self.source_lines = source.splitlines()
        self.tree = ast.parse(source, filename=str(path))
        self.verbose = verbose
        self.findings: list[Finding] = []
        self.checked: list[str] = []
        self.module = ModuleInfo(self.tree)
        self.imported: dict[str, Kind] = {}        # local name -> factory kind (from m import f)
        self.imported_modules: dict[str, ModuleInfo] = {}  # local alias -> module info
        self.boto_client_names: dict[str, str] = {}   # from boto3 import client [as x]
        self._load_imports()

    # -- imports of sibling modules, one level deep
    def _sibling(self, modname: str):
        candidate = self.path.parent / (modname.replace(".", "/") + ".py")
        if candidate.is_file() and candidate.resolve() != self.path.resolve():
            try:
                return ModuleInfo(ast.parse(candidate.read_text(encoding="utf-8")))
            except (SyntaxError, UnicodeDecodeError, OSError):
                return None
        return None

    def _load_imports(self):
        for node in self.tree.body:
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "boto3":
                    for a in node.names:
                        if a.name in ("client", "resource"):
                            self.boto_client_names[a.asname or a.name] = a.name
                    continue
                info = self._sibling(node.module) if node.level == 0 else None
                if info:
                    for a in node.names:
                        if a.name in info.factories:
                            self.imported[a.asname or a.name] = info.factories[a.name]
            elif isinstance(node, ast.Import):
                for a in node.names:
                    info = self._sibling(a.name)
                    if info:
                        self.imported_modules[a.asname or a.name] = info

    # -- what does an expression evaluate to?
    def kind_of(self, expr, env: dict) -> Kind | None:
        if isinstance(expr, ast.Name):
            return env.get(expr.id)
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name) and expr.value.id == "self":
            return env.get("self." + expr.attr)
        if not isinstance(expr, ast.Call):
            return None
        f = expr.func
        # <x>.client("svc") / client("svc") from boto3
        name = _callee_name(expr)
        if isinstance(f, ast.Name) and f.id in self.boto_client_names:
            name = self.boto_client_names[f.id]
        elif isinstance(f, ast.Name):
            name = None
        if name in ("client", "resource"):
            svc = _str_arg(expr, 0, "service_name")
            if svc is None:
                return None
            if name == "client" and svc in available_services():
                return Kind("client", svc)
            if name == "resource" and svc in available_resources():
                return Kind("resource", svc)
            return None
        # helper factories
        factory = None
        if isinstance(f, ast.Name):
            factory = self.module.factories.get(f.id) or self.imported.get(f.id)
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in self.imported_modules:
            factory = self.imported_modules[f.value.id].factories.get(f.attr)
        if factory is not None:
            if factory.what in ("client", "resource"):
                return factory
            svc = _str_arg(expr, 0, "service_name")
            base = factory.what.replace("_factory", "")
            if svc and ((base == "client" and svc in available_services())
                        or (base == "resource" and svc in available_resources())):
                return Kind(base, svc)
            return None
        # paginator / waiter / sub-resource from a known receiver
        if isinstance(f, ast.Attribute):
            recv = self.kind_of(f.value, env)
            if recv is None:
                return None
            if recv.what == "client" and f.attr in ("get_paginator", "get_waiter"):
                arg = _str_arg(expr, 0, "operation_name" if f.attr == "get_paginator" else "waiter_name")
                if arg is None:
                    return None
                return Kind("paginator" if f.attr == "get_paginator" else "waiter", recv.service, arg)
            if recv.what == "resource" and f.attr[:1].isupper():
                return Kind("subresource", recv.service, f.attr)
        return None

    # -- scopes
    def _collect_env(self, body_nodes, base_env: dict, self_attrs: dict | None = None) -> dict:
        """Map names assigned exactly one consistent Kind in this scope."""
        assigned: dict[str, set] = {}

        def visit(nodes):
            for node in nodes:
                for sub in ast.walk(node) if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else []:
                    targets, value = [], None
                    if isinstance(sub, ast.Assign):
                        targets, value = sub.targets, sub.value
                    elif isinstance(sub, ast.AnnAssign) and sub.value is not None:
                        targets, value = [sub.target], sub.value
                    elif isinstance(sub, (ast.AugAssign, ast.For, ast.AsyncFor, ast.With, ast.AsyncWith, ast.NamedExpr)):
                        if isinstance(sub, (ast.With, ast.AsyncWith)):
                            tgts = [i.optional_vars for i in sub.items if i.optional_vars is not None]
                        else:
                            tgts = [sub.target]
                        for t in (n for tg in tgts for n in ast.walk(tg)):
                            if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store):
                                assigned.setdefault(t.id, set()).add(None)
                        continue
                    for t in targets:
                        key = None
                        if isinstance(t, ast.Name):
                            key = t.id
                        elif isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                            key = "self." + t.attr
                        else:
                            for n in ast.walk(t):
                                if isinstance(n, ast.Name):
                                    assigned.setdefault(n.id, set()).add(None)
                            continue
                        assigned.setdefault(key, set()).add(("expr", value))

        visit(body_nodes)
        env = dict(base_env)
        # Two passes so that a name built from another local name resolves.
        for _ in range(2):
            for key, values in assigned.items():
                if key.startswith("self.") and self_attrs is not None:
                    continue
                kinds = set()
                for v in values:
                    kinds.add(None if v is None else self.kind_of(v[1], env))
                if len(kinds) == 1 and None not in kinds:
                    env[key] = kinds.pop()
                elif key in env:
                    del env[key]
        return env

    def _self_attrs(self, cls: ast.ClassDef, module_env: dict) -> dict:
        found: dict[str, set] = {}
        for node in ast.walk(cls):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                value = node.value
                for t in targets:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" and value is not None:
                        found.setdefault("self." + t.attr, set()).add(self.kind_of(value, module_env))
        return {k: next(iter(v)) for k, v in found.items() if len(v) == 1 and None not in v}

    def run(self):
        module_env = self._collect_env(self.tree.body, {})
        self._scan_body(self.tree.body, module_env)
        return self.findings

    def _scan_body(self, nodes, env):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                attrs = self._self_attrs(node, env)
                cls_env = dict(env)
                cls_env.update(attrs)
                self._scan_body(node.body, cls_env)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params = {a.arg for a in node.args.args + node.args.kwonlyargs + node.args.posonlyargs}
                base = {k: v for k, v in env.items() if k not in params}
                fenv = self._collect_env(node.body, base)
                self._scan_body(node.body, fenv)
            else:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call):
                        self._check_call(sub, env)
                # nested defs inside if/try blocks
                for sub in ast.iter_child_nodes(node):
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        self._scan_body([sub], env)

    # -- checks
    def _report(self, node, message):
        line = getattr(node, "lineno", 0)
        text = self.source_lines[line - 1].strip() if 0 < line <= len(self.source_lines) else ""
        self.findings.append(Finding(str(self.path), line, text, message))

    def _check_call(self, call: ast.Call, env):
        f = call.func
        if not isinstance(f, ast.Attribute):
            return
        recv = self.kind_of(f.value, env)
        if recv is None:
            return
        method = f.attr
        keywords = [k.arg for k in call.keywords if k.arg is not None]
        has_star = any(k.arg is None for k in call.keywords)
        where = f"{self.path}:{call.lineno}"
        if recv.what == "client":
            client = client_for(recv.service)
            if method in ("get_paginator", "get_waiter"):
                arg = _str_arg(call, 0, "operation_name" if method == "get_paginator" else "waiter_name")
                if arg is None:
                    return
                if method == "get_paginator" and not _can_paginate(client, arg):
                    self._report(call, f"{recv.service} has no paginator {arg!r}")
                elif method == "get_waiter" and arg not in client.waiter_names:
                    self._report(call, f"{recv.service} has no waiter {arg!r} (waiters: {', '.join(client.waiter_names) or 'none'})")
                self.checked.append(f"{where} {recv.service}.{method}({arg!r})")
                return
            if not hasattr(client, method):
                self._report(call, f"{recv.service} client has no method {method!r}")
                return
            op = client.meta.method_to_api_mapping.get(method)
            if op is None:
                self.checked.append(f"{where} {recv.service}.{method} (helper method)")
                return
            if call.args:
                self._report(call, f"{recv.service}.{method} accepts keyword arguments only")
            for p in check_operation_kwargs(recv.service, op, keywords, has_star or bool(call.args)):
                self._report(call, p)
            self.checked.append(f"{where} {recv.service}.{method}")
        elif recv.what == "paginator" and method == "paginate":
            client = client_for(recv.service)
            if not _can_paginate(client, recv.detail):
                return
            op = client.meta.method_to_api_mapping[recv.detail]
            for p in check_operation_kwargs(recv.service, op, keywords, has_star,
                                            extra_allowed=frozenset({"PaginationConfig"})):
                self._report(call, p)
            self.checked.append(f"{where} {recv.service} paginator {recv.detail}")
        elif recv.what == "waiter" and method == "wait":
            client = client_for(recv.service)
            if recv.detail not in client.waiter_names:
                return
            op = client.get_waiter(recv.detail).config.operation
            for p in check_operation_kwargs(recv.service, op, keywords, has_star,
                                            extra_allowed=frozenset({"WaiterConfig"})):
                self._report(call, p)
            self.checked.append(f"{where} {recv.service} waiter {recv.detail}")
        elif recv.what == "resource":
            res = resource_for(recv.service)
            if not hasattr(res, method):
                self._report(call, f"{recv.service} resource has no attribute {method!r}")
            else:
                self.checked.append(f"{where} {recv.service} resource .{method}")
        elif recv.what == "subresource":
            self._check_subresource(call, recv, method, keywords, has_star, where)

    def _check_subresource(self, call, recv, method, keywords, has_star, where):
        res = resource_for(recv.service)
        factory = getattr(res, recv.detail, None)
        if factory is None:
            return
        try:
            # Build a sub-resource with dummy identifiers to read its model.
            ident_count = len(_subresource_model(recv.service, recv.detail).identifiers)
            obj = factory(*["x"] * ident_count)
        except Exception:
            return
        if not hasattr(obj, method):
            self._report(call, f"{recv.service} {recv.detail} has no attribute {method!r}")
            return
        action = next((a for a in obj.meta.resource_model.actions if a.name == method), None)
        if action is None or action.request is None:
            self.checked.append(f"{where} {recv.service}.{recv.detail}.{method}")
            return
        filled = frozenset(p.target.split(".")[0].split("[")[0] for p in action.request.params)
        for p in check_operation_kwargs(recv.service, action.request.operation, keywords, has_star, skip_members=filled):
            self._report(call, p.replace(f"{recv.service}.{action.request.operation}",
                                         f"{recv.service}.{recv.detail}.{method} ({action.request.operation})"))
        self.checked.append(f"{where} {recv.service}.{recv.detail}.{method}")


def _can_paginate(client, name: str) -> bool:
    try:
        return bool(client.can_paginate(name))
    except KeyError:
        return False


@functools.lru_cache(maxsize=None)
def _subresource_model(service, name):
    res = resource_for(service)
    for sub in res.meta.resource_model.subresources:
        if sub.name == name:
            return sub.resource.model
    raise KeyError(name)


# --------------------------------------------------------------------------- CLI

def iter_py(paths):
    for p in paths:
        p = Path(p)
        if p.is_dir():
            yield from sorted(x for x in p.rglob("*.py") if "__pycache__" not in x.parts)
        elif p.suffix == ".py" and p.is_file():
            yield p


def scan_paths(paths, verbose=False):
    findings, checked, errors = [], [], []
    for path in iter_py(paths):
        try:
            source = path.read_text(encoding="utf-8")
            scanner = Scanner(path, source, verbose)
        except SyntaxError as exc:
            errors.append(f"{path}:{exc.lineno}: does not parse: {exc.msg}")
            continue
        findings.extend(scanner.run())
        checked.extend(scanner.checked)
    return findings, checked, errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check boto3 calls against botocore's service models (static, offline).")
    ap.add_argument("paths", nargs="+", help="Python files or directories")
    ap.add_argument("-v", "--verbose", action="store_true", help="list every call that was checked")
    args = ap.parse_args(argv)
    findings, checked, errors = scan_paths(args.paths, args.verbose)
    for e in errors:
        print(e)
    for f in findings:
        print(f)
    if args.verbose:
        for c in checked:
            print("checked", c)
    print(f"{len(checked)} boto3 call(s) checked, {len(findings)} problem(s)" + (f", {len(errors)} unparsable file(s)" if errors else ""))
    return 1 if findings or errors else 0


if __name__ == "__main__":
    sys.exit(main())
