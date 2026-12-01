"""
Brain Self Analyzer (BSA)

Núcleo responsável por construir o conhecimento estrutural
da própria Brainnet.

Não depende de IA.
Não depende de internet.
"""

from __future__ import annotations
import sys
sys.setrecursionlimit(10000) # Aumenta o limite de recursão do Python
import hashlib
import json
import os
import ast
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ==========================================================
# Estruturas básicas
# ==========================================================


@dataclass(slots=True)
class FileNode:

    path: Path
    relative_path: str

    extension: str

    size: int

    sha256: str

    modified: float

    imports: List[str] = field(default_factory=list)

    functions: List[str] = field(default_factory=list)

    classes: List[str] = field(default_factory=list)

    is_python: bool = False

    metadata: dict = field(default_factory=dict)


@dataclass(slots=True)
class ProjectSnapshot:

    root: Path

    files: Dict[str, FileNode] = field(default_factory=dict)

    folders: List[str] = field(default_factory=list)

    created_at: float = 0.0


# ==========================================================
# Brain Self Analyzer
# ==========================================================


class BrainSelfAnalyzer:

    IGNORE_DIRS = {
        "__pycache__",
        ".git",
        ".idea",
        ".vscode",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        "env",
        ".env",
        "_worktrees",
        "node_modules",
        "dataset",       # <-- Adicione estas pastas
        "logs",          # <--
        "models",
        "cache",
        ".pytest_v93_final",
        ".pytest_v94_final",
        ".pytest_v95_final"
    }
    # Para pegar todas as pastas .pytest_ dinamicamente, altere o filtro no scan:
    # dirs[:] = [d for d in dirs if d not in self.IGNORE_DIRS and not d.startswith(".pytest")]

    IGNORE_EXTENSIONS = {

        ".pyc",
        ".pyo",
        ".dll",
        ".exe",
        ".obj",
        ".o",
        ".class"

    }

    def __init__(self, project_root: Path):

        self.project_root = Path(project_root).resolve()

        self.snapshot = ProjectSnapshot(root=self.project_root)

        self.total_files = 0
        self.total_python = 0
        self.total_size = 0

    # ======================================================

    def scan(self):

        """
        Varre completamente o projeto.
        """

        self.snapshot.files.clear()
        self.snapshot.folders.clear()

        self.total_files = 0
        self.total_python = 0
        self.total_size = 0

        for root, dirs, files in os.walk(self.project_root):

            dirs[:] = [
                d
                for d in dirs
                if d not in self.IGNORE_DIRS
            ]

            current = Path(root)

            relative = current.relative_to(self.project_root)

            self.snapshot.folders.append(str(relative))

            for filename in files:

                file = current / filename

                self._index_file(file)

        return self.snapshot
        # ======================================================

    def _index_file(self, file: Path):

        """
        Indexa um único arquivo do projeto.
        """

        try:

            stat = file.stat()

        except Exception:
            return

        extension = file.suffix.lower()

        if extension in self.IGNORE_EXTENSIONS:
            return

        relative = file.relative_to(self.project_root)

        sha256 = self._calculate_sha256(file)

        node = FileNode(
            path=file,
            relative_path=str(relative).replace("\\", "/"),
            extension=extension,
            size=stat.st_size,
            modified=stat.st_mtime,
            sha256=sha256,
            is_python=(extension == ".py"),
        )

        self.total_files += 1
        self.total_size += stat.st_size

        if node.is_python:
            self.total_python += 1
            self._inspect_python(node)

        self.snapshot.files[node.relative_path] = node

    # ======================================================

    def _calculate_sha256(self, file: Path) -> str:

        """
        Calcula SHA256 do arquivo.
        """

        h = hashlib.sha256()

        try:

            with open(file, "rb") as f:

                while True:

                    block = f.read(1024 * 1024)

                    if not block:
                        break

                    h.update(block)

        except Exception:

            return ""

        return h.hexdigest()

    # ======================================================

    def save_snapshot(self, output: Path):

        """
        Salva o snapshot estrutural em JSON.
        """

        output = Path(output)

        output.parent.mkdir(parents=True, exist_ok=True)

        data = {

            "root": str(self.project_root),

            "files": {},

            "statistics": {

                "total_files": self.total_files,
                "python_files": self.total_python,
                "total_size": self.total_size

            }

        }

        for path, node in self.snapshot.files.items():

            data["files"][path] = {

                "extension": node.extension,
                "size": node.size,
                "sha256": node.sha256,
                "modified": node.modified,
                "imports": node.imports,
                "functions": node.functions,
                "classes": node.classes

            }

        with open(output, "w", encoding="utf8") as f:

            json.dump(
                data,
                f,
                indent=4,
                ensure_ascii=False
            )

    # ======================================================

    def load_snapshot(self, snapshot_file: Path):

        """
        Carrega snapshot previamente salvo.
        """

        snapshot_file = Path(snapshot_file)

        with open(snapshot_file, encoding="utf8") as f:

            return json.load(f)

    # ======================================================

    def statistics(self):

        """
        Estatísticas rápidas do projeto.
        """

        return {

            "files": self.total_files,

            "python": self.total_python,

            "size": self.total_size,

            "folders": len(self.snapshot.folders)

        }
    import ast


    # ======================================================

    def _inspect_python(self, node: FileNode):

        """
        Analisa um arquivo Python usando AST.
        Extrai conhecimento estrutural sem executar código.
        """

        try:

            source = node.path.read_text(
                encoding="utf8",
                errors="ignore"
            )

        except Exception:
            return

        try:
         tree = ast.parse(source)
        except SyntaxError:
            return
        except RecursionError:
            return

        visitor = _PythonVisitor()

        visitor.visit(tree)

        node.imports.extend(sorted(visitor.imports))
        node.functions.extend(visitor.functions)
        node.classes.extend(visitor.classes)

        node.metadata = {

            "methods": visitor.methods,

            "decorators": visitor.decorators,

            "inheritance": visitor.inheritance,

            "async_functions": visitor.async_functions,

            "lines": len(source.splitlines()),

            "docstring": ast.get_docstring(tree),

        }


# ==========================================================
# Visitor AST
# ==========================================================


class _PythonVisitor(ast.NodeVisitor):

    def __init__(self):

        self.imports = set()

        self.functions = []

        self.classes = []

        self.methods = {}

        self.decorators = {}

        self.inheritance = {}

        self.async_functions = []

        self.current_class = None


    # ------------------------------------------------------

    def visit_Import(self, node):

        for alias in node.names:

            self.imports.add(alias.name)

        self.generic_visit(node)


    # ------------------------------------------------------

    def visit_ImportFrom(self, node):

        module = node.module or ""

        self.imports.add(module)

        self.generic_visit(node)


    # ------------------------------------------------------

    def visit_ClassDef(self, node):

        self.classes.append(node.name)

        bases = []

        for base in node.bases:

            try:

                bases.append(ast.unparse(base))

            except Exception:

                bases.append(type(base).__name__)

        self.inheritance[node.name] = bases

        previous = self.current_class

        self.current_class = node.name

        self.methods[node.name] = []

        self.generic_visit(node)

        self.current_class = previous


    # ------------------------------------------------------

    def visit_FunctionDef(self, node):

        if self.current_class:

            self.methods[self.current_class].append(node.name)

        else:

            self.functions.append(node.name)

        self.decorators[node.name] = [

            self._expr_to_text(d)

            for d in node.decorator_list

        ]

        self.generic_visit(node)


    # ------------------------------------------------------

    def visit_AsyncFunctionDef(self, node):

     if self.current_class:
        self.methods[self.current_class].append(node.name)
     else:
        self.functions.append(node.name)

     self.async_functions.append(node.name)

     self.decorators[node.name] = [
        self._expr_to_text(d)
        for d in node.decorator_list
    ]

     self.generic_visit(node)
    # ------------------------------------------------------

    def _expr_to_text(self, expr):

        try:

            return ast.unparse(expr)

        except Exception:

            return type(expr).__name__
        # ==========================================================
# KNOWLEDGE GRAPH
# ==========================================================

    def build_graph(self):

        """
        Constrói o grafo estrutural do projeto.

        Retorna:

            grafo[A] = {
                "imports": [...],
                "imported_by": [...],
                "classes": [...],
                "functions": [...]
            }
        """

        graph = {}

        for path, node in self.snapshot.files.items():

            graph[path] = {

                "imports": list(node.imports),

                "imported_by": [],

                "classes": list(node.classes),

                "functions": list(node.functions),

                "methods": node.metadata.get("methods", {}),

                "decorators": node.metadata.get("decorators", {}),

                "inheritance": node.metadata.get("inheritance", {})

            }

        # --------------------------------------------

        python_lookup = {}

        for path in self.snapshot.files:

            module = (
                path
                .replace("\\", "/")
                .replace("/", ".")
                .replace(".py", "")
            )

            python_lookup[module] = path

        # --------------------------------------------

        for path, node in self.snapshot.files.items():

            for imported in node.imports:

                target = python_lookup.get(imported)

                if target is None:
                    continue

                graph[target]["imported_by"].append(path)

        self.graph = graph

        return graph

    # ======================================================

    def dependency_tree(self, module_path):

        """
        Dependências diretas.
        """

        if not hasattr(self, "graph"):
            self.build_graph()

        return self.graph.get(module_path)

    # ======================================================

    def reverse_dependencies(self, module_path):

        """
        Quem depende deste módulo.
        """

        if not hasattr(self, "graph"):
            self.build_graph()

        node = self.graph.get(module_path)

        if node is None:
            return []

        return node["imported_by"]

    # ======================================================

    def orphan_modules(self):

        """
        Módulos sem nenhuma dependência.

        Bons candidatos a código morto.
        """

        if not hasattr(self, "graph"):
            self.build_graph()

        result = []

        for module, node in self.graph.items():

            if (
                len(node["imports"]) == 0 and
                len(node["imported_by"]) == 0
            ):
                result.append(module)

        return sorted(result)

    # ======================================================

    def most_connected_modules(self, top=20):

        """
        Retorna os módulos mais importantes
        da arquitetura.
        """

        if not hasattr(self, "graph"):
            self.build_graph()

        ranking = []

        for module, node in self.graph.items():

            score = (

                len(node["imports"]) +

                len(node["imported_by"])

            )

            ranking.append((score, module))

        ranking.sort(reverse=True)

        return ranking[:top]

    # ======================================================

    def export_graph(self, output):

        """
        Exporta o grafo estrutural.
        """

        if not hasattr(self, "graph"):
            self.build_graph()

        output = Path(output)

        output.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(output, "w", encoding="utf8") as f:

            json.dump(
                self.graph,
                f,
                indent=4,
                ensure_ascii=False
            )