import ast, symtable, builtins, sys, pathlib, re
ROOT = pathlib.Path("."); files = [p for p in list(ROOT.glob("core/*.py")) + list(ROOT.glob("core/services/*.py")) + list(ROOT.glob("core/management/commands/*.py")) if p.name != "__init__.py"]
mods = {}
def top_names(tree):
    n = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): n.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names: n.add((a.asname or a.name).split(".")[0])
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                for x in ast.walk(t):
                    if isinstance(x, ast.Name): n.add(x.id)
        elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For)):
            for x in ast.walk(node):
                if isinstance(x, (ast.FunctionDef, ast.ClassDef)): n.add(x.name)
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store): n.add(x.id)
                if isinstance(x, (ast.Import, ast.ImportFrom)):
                    for a in x.names: n.add((a.asname or a.name).split(".")[0])
    return n
trees = {}
for p in files:
    src = p.read_text(); trees[p] = (ast.parse(src), src)
    mods[p.stem] = top_names(trees[p][0])
problems = []
for p, (tree, src) in trees.items():
    glob = mods[p.stem] | set(dir(builtins)) | {"__file__", "__name__"}
    st = symtable.symtable(src, str(p), "exec")
    def walk(t):
        for s in t.get_symbols():
            if s.is_referenced() and s.is_global() and not s.is_assigned() and s.get_name() not in glob and t.get_type() == "function":
                problems.append(f"{p}: undefined name '{s.get_name()}' in {t.get_name()}()")
        for c in t.get_children(): walk(c)
    walk(st)
    # attribute access on sibling service modules / names imported from them
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level >= 1 and (node.module in (None, "") or node.module == "services"):
            for a in node.names: imported[a.asname or a.name] = a.name
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in imported and imported[node.value.id] in mods:
            m = imported[node.value.id]
            if node.attr not in mods[m] and not node.attr.startswith("__"): problems.append(f"{p}:{node.lineno}: {node.value.id}.{node.attr} does not exist in services/{m}.py")
print("\n".join(sorted(set(problems))) or "no undefined names / missing module attributes found"); print(len(files), "files checked")
