"""Tree-sitter based code parsing.

The code analysis agent uses this service to turn raw file contents into
structural facts (functions, methods, classes, imports) that the specialist
agents and the conflict resolver can reason over.

The service degrades gracefully: if tree-sitter (or a grammar for a given
language) is unavailable, callers receive empty results and can fall back to
their regex based extraction.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

logger = logging.getLogger(__name__)

try:  # tree-sitter core
    import tree_sitter
    from tree_sitter import Node as TSNode
except Exception:  # pragma: no cover - optional dependency
    tree_sitter = None
    TSNode = Any  # type: ignore

try:  # bundled grammars for ~150 languages
    from tree_sitter_language_pack import get_language as _get_language
except Exception:  # pragma: no cover - optional dependency
    _get_language = None


# Extension -> tree-sitter language name.
_EXTENSION_LANGUAGES: Dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".java": "java",
    ".rs": "rust",
    ".rb": "ruby",
    ".cs": "csharp",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".php": "php",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".scala": "scala",
}

# Node types that represent callable definitions and type definitions.
_LANGUAGE_NODES: Dict[str, Dict[str, set]] = {
    "python": {
        "function": {"function_definition"},
        "class": {"class_definition"},
        "import": {"import_statement", "import_from_statement", "future_import_statement"},
    },
    "javascript": {
        "function": {
            "function_declaration",
            "generator_function_declaration",
            "function_expression",
            "arrow_function",
            "method_definition",
        },
        "class": {"class_declaration", "class_expression"},
        "import": {"import_statement"},
    },
    "typescript": {
        "function": {
            "function_declaration",
            "generator_function_declaration",
            "function_expression",
            "arrow_function",
            "method_definition",
        },
        "class": {"class_declaration", "class_expression", "abstract_class_declaration"},
        "import": {"import_statement"},
    },
    "go": {
        "function": {"function_declaration", "method_declaration"},
        "class": {"type_declaration"},
        "import": {"import_declaration"},
    },
    "java": {
        "function": {"method_declaration", "constructor_declaration"},
        "class": {
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
            "record_declaration",
        },
        "import": {"import_declaration"},
    },
    "rust": {
        "function": {"function_item"},
        "class": {"struct_item", "enum_item", "trait_item", "impl_item"},
        "import": {"use_declaration"},
    },
    "ruby": {
        "function": {"method", "singleton_method"},
        "class": {"class", "module"},
        "import": set(),
    },
    "csharp": {
        "function": {"method_declaration", "constructor_declaration"},
        "class": {
            "class_declaration",
            "interface_declaration",
            "struct_declaration",
            "record_declaration",
        },
        "import": {"using_directive"},
    },
}
_LANGUAGE_NODES["tsx"] = _LANGUAGE_NODES["typescript"]


class TreeSitterCodeParser:
    """Parse source files with tree-sitter and expose structural facts."""

    def __init__(self) -> None:
        self._parsers: Dict[str, Any] = {}
        self._failed_languages: set = set()

    @property
    def available(self) -> bool:
        return tree_sitter is not None and _get_language is not None

    def language_for_path(self, file_path: str) -> Optional[str]:
        """Return the tree-sitter language name for a file path."""
        lower = (file_path or "").lower()
        for ext, language in _EXTENSION_LANGUAGES.items():
            if lower.endswith(ext):
                return language
        return None

    def _get_parser(self, language: str):
        if not self.available:
            return None
        if language in self._parsers:
            return self._parsers[language]
        if language in self._failed_languages:
            return None
        try:
            ts_language = _get_language(language)
            try:
                parser = tree_sitter.Parser(ts_language)
            except TypeError:  # tree-sitter < 0.22
                parser = tree_sitter.Parser()
                parser.set_language(ts_language)
            self._parsers[language] = parser
            return parser
        except Exception as exc:  # pragma: no cover - depends on installed grammars
            logger.debug("tree-sitter grammar unavailable for %s: %s", language, exc)
            self._failed_languages.add(language)
            return None

    def parse(self, content: str, file_path: str):
        """Parse content and return the tree-sitter tree, or None."""
        if not content:
            return None
        language = self.language_for_path(file_path)
        if not language:
            return None
        parser = self._get_parser(language)
        if parser is None:
            return None
        try:
            return parser.parse(content.encode("utf-8", errors="replace"))
        except Exception as exc:  # pragma: no cover - malformed input
            logger.debug("tree-sitter parse failed for %s: %s", file_path, exc)
            return None

    def extract_structures(self, content: str, file_path: str) -> List[Dict[str, Any]]:
        """Extract functions, methods and classes from a source file.

        Each structure is a dict with: name, type, file_path, line_start,
        line_end, signature, language.
        """
        language = self.language_for_path(file_path)
        tree = self.parse(content, file_path)
        if not language or tree is None:
            return []

        node_types = _LANGUAGE_NODES.get(language, {})
        wanted = node_types.get("function", set()) | node_types.get("class", set())
        if not wanted:
            return []

        structures: List[Dict[str, Any]] = []
        lines = content.splitlines()

        for node in self._walk(tree.root_node):
            if node.type not in wanted:
                continue
            name = self._node_name(node)
            if not name:
                continue
            kind = "class" if node.type in node_types.get("class", set()) else "function"
            if node.type in {"method_definition", "method_declaration"}:
                kind = "method"
            start = node.start_point.row + 1
            end = self._end_line(node)
            structures.append(
                {
                    "name": name,
                    "type": kind,
                    "file_path": file_path,
                    "line_start": start,
                    "line_end": end,
                    "signature": self._signature(lines, node),
                    "language": language,
                }
            )

        # De-duplicate: decorated definitions can be visited through wrappers.
        deduped: Dict[Tuple[str, int, int], Dict[str, Any]] = {}
        for item in structures:
            deduped[(item["name"], item["line_start"], item["line_end"])] = item
        return sorted(deduped.values(), key=lambda item: (item["line_start"], item["line_end"]))

    def extract_imports(self, content: str, file_path: str) -> List[Dict[str, Any]]:
        """Extract imports from a source file as {module, names, file_path, line}."""
        language = self.language_for_path(file_path)
        tree = self.parse(content, file_path)
        if not language or tree is None:
            return []

        node_types = _LANGUAGE_NODES.get(language, {})
        wanted = node_types.get("import", set())
        if not wanted:
            return []

        imports: List[Dict[str, Any]] = []
        seen: set = set()

        for node in self._walk(tree.root_node):
            if node.type not in wanted:
                continue
            text = self._node_text(node, content)
            if not text:
                continue
            for module, names in self._parse_import_text(text, language):
                key = (module, tuple(names), node.start_point.row + 1)
                if key in seen:
                    continue
                seen.add(key)
                imports.append(
                    {
                        "module": module,
                        "names": names or [module],
                        "file_path": file_path,
                        "line": node.start_point.row + 1,
                    }
                )
        return imports

    def find_functions_in_range(
        self, content: str, file_path: str, start_line: int, end_line: int
    ) -> List[Dict[str, Any]]:
        """Return functions/methods overlapping the given 1-based line range."""
        structures = self.extract_structures(content, file_path)
        return [
            item
            for item in structures
            if item["type"] in {"function", "method"}
            and item["line_start"] <= end_line
            and item["line_end"] >= start_line
        ]

    def find_classes_in_range(
        self, content: str, file_path: str, start_line: int, end_line: int
    ) -> List[Dict[str, Any]]:
        """Return classes overlapping the given 1-based line range."""
        structures = self.extract_structures(content, file_path)
        return [
            item
            for item in structures
            if item["type"] == "class"
            and item["line_start"] <= end_line
            and item["line_end"] >= start_line
        ]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _walk(self, root: TSNode) -> Iterable[TSNode]:
        stack = [root]
        while stack:
            node = stack.pop()
            yield node
            stack.extend(reversed(node.children))

    @staticmethod
    def _end_line(node: TSNode) -> int:
        end = node.end_point
        line = end.row + 1 if end.column > 0 else end.row
        return max(node.start_point.row + 1, line)

    @staticmethod
    def _node_text(node: TSNode, content: str) -> str:
        try:
            return content.encode("utf-8", errors="replace")[
                node.start_byte : node.end_byte
            ].decode("utf-8", errors="replace")
        except Exception:
            return ""

    def _signature(self, lines: List[str], node: TSNode) -> Optional[str]:
        if not lines:
            return None
        row = node.start_point.row
        if row < 0 or row >= len(lines):
            return None
        signature = lines[row].strip()
        # Multi-line signatures: stop at the first structural delimiter.
        for delimiter in ("{", "=>"):
            if delimiter in signature:
                signature = signature.split(delimiter, 1)[0].rstrip()
        return signature[:300] or None

    def _node_name(self, node: TSNode) -> Optional[str]:
        # Direct name field (python/js/java/go/rust/csharp).
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            return name_node.text.decode("utf-8", errors="replace")

        if node.type == "arrow_function":
            parent = node.parent
            if parent is not None and parent.type == "variable_declarator":
                name_node = parent.child_by_field_name("name")
                if name_node is not None:
                    return name_node.text.decode("utf-8", errors="replace")
            return None

        if node.type == "function_expression":
            parent = node.parent
            if parent is not None and parent.type == "variable_declarator":
                name_node = parent.child_by_field_name("name")
                if name_node is not None:
                    return name_node.text.decode("utf-8", errors="replace")

        if node.type == "type_declaration":  # Go
            for child in node.children:
                if child.type == "type_spec":
                    name_node = child.child_by_field_name("name")
                    if name_node is not None:
                        return name_node.text.decode("utf-8", errors="replace")

        if node.type == "impl_item":  # Rust
            type_node = node.child_by_field_name("type")
            if type_node is not None:
                return type_node.text.decode("utf-8", errors="replace")

        return None

    def _parse_import_text(self, text: str, language: str) -> List[Tuple[str, List[str]]]:
        text = " ".join(text.split())
        if language == "python":
            return self._parse_python_import(text)
        if language in {"javascript", "typescript", "tsx"}:
            return self._parse_js_import(text)
        if language in {"go"}:
            return self._parse_go_import(text)
        if language == "java":
            return self._parse_java_import(text)
        if language == "rust":
            return self._parse_rust_use(text)
        if language == "csharp":
            return self._parse_csharp_using(text)
        return []

    @staticmethod
    def _parse_python_import(text: str) -> List[Tuple[str, List[str]]]:
        if text.startswith("from "):
            match = re.match(r"from\s+([\w.]+)\s+import\s+(.+)", text)
            if not match:
                return []
            module, raw_names = match.groups()
            names = [
                part.strip().split(" as ")[0].strip()
                for part in raw_names.strip("() ").split(",")
                if part.strip()
            ]
            return [(module, names)]
        if text.startswith("import "):
            results = []
            for part in text[len("import ") :].split(","):
                module = part.strip().split(" as ")[0].strip()
                if module:
                    results.append((module, [module]))
            return results
        return []

    @staticmethod
    def _parse_js_import(text: str) -> List[Tuple[str, List[str]]]:
        # Side-effect import: import "module"
        side_effect = re.match(r"import\s+['\"]([^'\"]+)['\"]", text)
        if side_effect:
            return [(side_effect.group(1), [])]

        match = re.match(
            r"import\s+(.+?)\s+from\s+['\"]([^'\"]+)['\"]", text
        )
        if not match:
            return []
        clause, module = match.groups()
        names: List[str] = []
        # import Foo from "m"
        default_match = re.match(r"^(\w+)", clause.strip())
        if default_match:
            names.append(default_match.group(1))
        # import * as ns from "m"
        namespace_match = re.search(r"\*\s+as\s+(\w+)", clause)
        if namespace_match:
            names.append(namespace_match.group(1))
        # import { a, b as c } from "m"
        braces = re.search(r"\{([^}]*)\}", clause)
        if braces:
            names.extend(
                part.strip().split(" as ")[0].strip()
                for part in braces.group(1).split(",")
                if part.strip()
            )
        return [(module, names)]

    @staticmethod
    def _parse_go_import(text: str) -> List[Tuple[str, List[str]]]:
        modules = re.findall(r"['\"]([^'\"]+)['\"]", text)
        return [(module, [module.rsplit("/", 1)[-1]]) for module in modules]

    @staticmethod
    def _parse_java_import(text: str) -> List[Tuple[str, List[str]]]:
        match = re.match(r"import\s+(?:static\s+)?([\w.]+)\s*;?", text)
        if not match:
            return []
        module = match.group(1)
        return [(module, [module.rsplit(".", 1)[-1]])]

    @staticmethod
    def _parse_rust_use(text: str) -> List[Tuple[str, List[str]]]:
        match = re.match(r"use\s+(.+?);?$", text)
        if not match:
            return []
        path = match.group(1).strip()
        names: List[str] = []
        braces = re.search(r"\{([^}]*)\}", path)
        if braces:
            names = [part.strip() for part in braces.group(1).split(",") if part.strip()]
            path = path[: braces.start()].rstrip(":")
        module = path.strip(": ")
        return [(module or path, names)]

    @staticmethod
    def _parse_csharp_using(text: str) -> List[Tuple[str, List[str]]]:
        match = re.match(r"using\s+(?:static\s+)?([\w.]+)\s*;?", text)
        if not match:
            return []
        module = match.group(1)
        return [(module, [module.rsplit(".", 1)[-1]])]


code_parser = TreeSitterCodeParser()
