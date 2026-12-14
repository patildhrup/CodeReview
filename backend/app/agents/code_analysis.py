"""Code Analysis Agent - prepares context for specialist agents."""
import logging
from typing import Dict, List, Any
import re

from backend.app.schemas.agent_output import (
    CodeAnalysisOutput, CodeStructure, ImportInfo, ChangedFunction
)
from backend.app.services.code_parser import code_parser
from backend.app.services.llm import llm_service, CODE_ANALYSIS_SYSTEM_PROMPT, HUMAN_PROMPT_TEMPLATES

logger = logging.getLogger(__name__)


class CodeAnalysisAgent:
    """Agent that analyzes PR structure and prepares shared context."""
    
    def __init__(self):
        self.chain = llm_service.create_structured_chain(
            system_prompt=CODE_ANALYSIS_SYSTEM_PROMPT,
            output_schema=CodeAnalysisOutput,
            human_prompt_template=HUMAN_PROMPT_TEMPLATES["code_analysis"]
        )
    
    async def analyze(self, pr_context: Dict[str, Any]) -> CodeAnalysisOutput:
        """Analyze PR and produce structured context."""
        try:
            # Prepare summaries for the prompt
            changed_files_summary = self._summarize_changed_files(pr_context.get("files", []))
            patches_summary = self._summarize_patches(pr_context.get("patches", {}))
            source_files_summary = self._summarize_source_files(pr_context.get("source_files", {}))
            test_files_summary = self._summarize_test_files(pr_context.get("test_files", {}))
            
            # Invoke LLM
            result = await self.chain.ainvoke({
                "pr_title": pr_context.get("pr_title", ""),
                "pr_description": pr_context.get("pr_description", ""),
                "source_branch": pr_context.get("source_branch", ""),
                "target_branch": pr_context.get("target_branch", ""),
                "head_sha": pr_context.get("head_sha", ""),
                "changed_files_summary": changed_files_summary,
                "patches_summary": patches_summary,
                "source_files_summary": source_files_summary,
                "test_files_summary": test_files_summary,
            })
            
            # Enhance with programmatic analysis
            result = self._enhance_with_programmatic_analysis(result, pr_context)
            
            logger.info(f"Code analysis complete: {len(result.changed_functions)} functions, {len(result.changed_classes)} classes")
            return result
            
        except Exception as e:
            logger.error(f"Code analysis failed: {e}")
            # Even without the LLM, structural facts are available from the
            # deterministic parser. Return them so downstream agents can work.
            result = CodeAnalysisOutput(
                agent_name="code_analysis",
                summary=f"LLM analysis failed; deterministic structure extracted: {e}",
                errors=[str(e)]
            )
            try:
                result = self._enhance_with_programmatic_analysis(result, pr_context)
            except Exception as parse_error:  # pragma: no cover - defensive
                logger.error(f"Deterministic code analysis failed: {parse_error}")
                result.errors.append(str(parse_error))
            result.metadata["llm"] = "unavailable"
            return result
    
    def _summarize_changed_files(self, files: List[Dict[str, Any]]) -> str:
        """Create summary of changed files."""
        lines = []
        for f in files[:50]:  # Limit to 50 files
            lines.append(f"- {f['filename']} ({f['status']}): +{f['additions']}/-{f['deletions']}")
        if len(files) > 50:
            lines.append(f"... and {len(files) - 50} more files")
        return "\n".join(lines)
    
    def _summarize_patches(self, patches: Dict[str, Any]) -> str:
        """Create summary of patches."""
        lines = []
        for filename, patch in list(patches.items())[:30]:
            lines.append(f"\n--- {filename} ---")
            for hunk in patch.get("hunks", [])[:5]:  # Limit hunks
                lines.append(f"  @@ -{hunk['source_start']},{hunk['source_length']} +{hunk['target_start']},{hunk['target_length']} @@")
                for line in hunk.get("lines", [])[:10]:  # Limit lines per hunk
                    lines.append(f"  {line['line_type']} {line['value'][:80]}")
        return "\n".join(lines)
    
    def _summarize_source_files(self, source_files: Dict[str, str]) -> str:
        """Create summary of source files."""
        lines = []
        for filename, content in list(source_files.items())[:20]:
            lines.append(f"\n--- {filename} ---")
            # Show first 100 lines or key structures
            lines.append(content[:3000])
            if len(content) > 3000:
                lines.append(f"... ({len(content)} total chars)")
        return "\n".join(lines)
    
    def _summarize_test_files(self, test_files: Dict[str, str]) -> str:
        """Create summary of test files."""
        lines = []
        for filename, content in list(test_files.items())[:15]:
            lines.append(f"\n--- {filename} ---")
            lines.append(content[:2000])
            if len(content) > 2000:
                lines.append(f"... ({len(content)} total chars)")
        if not lines:
            return "No test files found."
        return "\n".join(lines)
    
    def _enhance_with_programmatic_analysis(
        self, 
        result: CodeAnalysisOutput, 
        pr_context: Dict[str, Any]
    ) -> CodeAnalysisOutput:
        """Enhance LLM output with programmatic analysis."""
        source_files = pr_context.get("source_files", {})
        patches = pr_context.get("patches", {})
        
        # Extract changed functions programmatically (tree-sitter first)
        changed_functions = self._extract_changed_functions(patches, source_files)
        result.changed_functions = changed_functions

        # Extract changed classes programmatically (tree-sitter first)
        changed_classes = self._extract_changed_classes(patches, source_files)
        result.changed_classes = changed_classes

        # Extract imports
        imports = self._extract_imports(source_files)
        result.imports = imports

        # Record which parser produced the structural facts so the review is auditable.
        result.metadata["parser"] = "tree-sitter" if code_parser.available else "regex-fallback"
        result.metadata["changed_function_count"] = len(changed_functions)
        result.metadata["changed_class_count"] = len(changed_classes)
        
        # Build dependency graph
        dependencies = self._build_dependency_graph(source_files)
        result.dependencies = dependencies
        
        # Map test files to source files
        test_files = pr_context.get("test_files", {})
        result.test_files = list(test_files.keys())
        related_tests = self._map_tests_to_source(source_files, test_files)
        result.related_test_files = related_tests
        
        return result
    
    def _extract_changed_functions(
        self,
        patches: Dict[str, Any],
        source_files: Dict[str, str]
    ) -> List[ChangedFunction]:
        """Extract functions that were changed in the PR using tree-sitter."""
        changed_functions: List[ChangedFunction] = []
        seen = set()

        for filename, patch in patches.items():
            if patch.get("parse_error"):
                continue

            content = source_files.get(filename, "")
            if not content:
                continue

            for hunk in patch.get("hunks", []):
                start_line = hunk.get("target_start", 1)
                end_line = start_line + hunk.get("target_length", 0)

                functions = code_parser.find_functions_in_range(
                    content, filename, start_line, end_line
                )
                # Only fall back to regex when tree-sitter cannot handle the file.
                if not functions and not (
                    code_parser.available and code_parser.language_for_path(filename)
                ):
                    functions = self._find_functions_in_range_regex(
                        content, start_line, end_line
                    )

                for func in functions:
                    key = (filename, func["name"], func["line_start"])
                    if key in seen:
                        continue
                    seen.add(key)
                    changed_functions.append(ChangedFunction(
                        name=func["name"],
                        file_path=filename,
                        line_start=func["line_start"],
                        line_end=func["line_end"],
                        change_type="modified",
                        signature=func.get("signature"),
                        surrounding_context=self._surrounding_context(
                            content, func["line_start"], func["line_end"]
                        )
                    ))

        return sorted(changed_functions, key=lambda f: (f.file_path, f.line_start))

    def _extract_changed_classes(
        self,
        patches: Dict[str, Any],
        source_files: Dict[str, str]
    ) -> List[CodeStructure]:
        """Extract classes touched by the PR using tree-sitter."""
        changed_classes: List[CodeStructure] = []
        seen = set()

        for filename, patch in patches.items():
            if patch.get("parse_error"):
                continue

            content = source_files.get(filename, "")
            if not content or not (code_parser.available and code_parser.language_for_path(filename)):
                continue

            for hunk in patch.get("hunks", []):
                start_line = hunk.get("target_start", 1)
                end_line = start_line + hunk.get("target_length", 0)
                for cls in code_parser.find_classes_in_range(
                    content, filename, start_line, end_line
                ):
                    key = (filename, cls["name"], cls["line_start"])
                    if key in seen:
                        continue
                    seen.add(key)
                    changed_classes.append(CodeStructure(
                        name=cls["name"],
                        type="class",
                        file_path=filename,
                        line_start=cls["line_start"],
                        line_end=cls["line_end"],
                        signature=cls.get("signature"),
                    ))

        return sorted(changed_classes, key=lambda c: (c.file_path, c.line_start))

    @staticmethod
    def _surrounding_context(content: str, start_line: int, end_line: int) -> str:
        """Return a small context window around a definition."""
        lines = content.split('\n')
        start = max(0, start_line - 3)
        end = min(len(lines), end_line + 2)
        return '\n'.join(lines[start:end])

    def _find_functions_in_range_regex(
        self, 
        content: str, 
        start_line: int, 
        end_line: int
    ) -> List[Dict[str, Any]]:
        """Regex fallback for function definitions in a line range."""
        functions = []
        lines = content.split('\n')
        
        # Simple regex patterns for different languages
        patterns = [
            (r'^(async\s+)?def\s+(\w+)\s*\(', 'python'),
            (r'^(public|private|protected)?\s*(static\s+)?\w+\s+(\w+)\s*\([^)]*\)\s*\{', 'java'),
            (r'^(function\s+(\w+)|const\s+(\w+)\s*=\s*(async\s+)?\([^)]*\)\s*=>)', 'javascript'),
            (r'^func\s+(\w+)\s*\(', 'go'),
        ]
        
        for i, line in enumerate(lines):
            line_num = i + 1
            if line_num < start_line or line_num > end_line:
                continue
            
            for pattern, lang in patterns:
                match = re.search(pattern, line)
                if match:
                    # Extract function name
                    if lang == 'python':
                        name = match.group(2)
                    elif lang == 'java':
                        name = match.group(3)
                    elif lang == 'javascript':
                        name = match.group(2) or match.group(3)
                    elif lang == 'go':
                        name = match.group(1)
                    else:
                        name = "unknown"
                    
                    # Find function end (simplified)
                    func_end = self._find_function_end(lines, i, lang)
                    
                    functions.append({
                        "name": name,
                        "line_start": line_num,
                        "line_end": func_end,
                        "signature": line.strip(),
                        "context": '\n'.join(lines[max(0,i-5):min(len(lines), func_end+5)])
                    })
        
        return functions
    
    def _find_function_end(self, lines: List[str], start_idx: int, lang: str) -> int:
        """Find the end line of a function (simplified)."""
        if lang == 'python':
            # Find next line with same or less indentation that's not empty/comment
            start_indent = len(lines[start_idx]) - len(lines[start_idx].lstrip())
            for i in range(start_idx + 1, len(lines)):
                line = lines[i]
                if line.strip() and not line.strip().startswith('#'):
                    indent = len(line) - len(line.lstrip())
                    if indent <= start_indent:
                        return i
            return len(lines)
        else:
            # For brace-based languages, count braces
            brace_count = 0
            for i in range(start_idx, len(lines)):
                brace_count += lines[i].count('{') - lines[i].count('}')
                if brace_count == 0 and i > start_idx:
                    return i + 1
            return len(lines)
    
    def _extract_imports(self, source_files: Dict[str, str]) -> List[ImportInfo]:
        """Extract imports from source files using tree-sitter."""
        imports: List[ImportInfo] = []

        for filename, content in source_files.items():
            if not content:
                continue

            parsed = code_parser.extract_imports(content, filename)
            if parsed or (code_parser.available and code_parser.language_for_path(filename)):
                for item in parsed:
                    imports.append(ImportInfo(
                        module=item["module"],
                        names=item["names"],
                        file_path=filename,
                        line=item["line"],
                    ))
            else:
                imports.extend(self._extract_imports_regex(filename, content))

        return imports

    def _extract_imports_regex(self, filename: str, content: str) -> List[ImportInfo]:
        """Regex fallback for import extraction."""
        imports = []
        lines = content.split('\n')

        for i, line in enumerate(lines):
            line_num = i + 1

            # Python imports
            if filename.endswith('.py'):
                # import x
                match = re.match(r'^import\s+([\w.]+)', line.strip())
                if match:
                    imports.append(ImportInfo(
                        module=match.group(1),
                        names=[match.group(1)],
                        file_path=filename,
                        line=line_num
                    ))
                # from x import y
                match = re.match(r'^from\s+([\w.]+)\s+import\s+(.+)', line.strip())
                if match:
                    names = [n.strip() for n in match.group(2).split(',')]
                    imports.append(ImportInfo(
                        module=match.group(1),
                        names=names,
                        file_path=filename,
                        line=line_num
                    ))

            # JavaScript/TypeScript imports
            elif filename.endswith(('.js', '.ts', '.jsx', '.tsx')):
                # import x from 'y'
                match = re.match(r'^import\s+(?:(\w+)|{([^}]+)})\s+from\s+[\'"]([^\'"]+)[\'"]', line.strip())
                if match:
                    if match.group(1):
                        names = [match.group(1)]
                    else:
                        names = [n.strip() for n in match.group(2).split(',')]
                    imports.append(ImportInfo(
                        module=match.group(3),
                        names=names,
                        file_path=filename,
                        line=line_num
                    ))

        return imports
    
    def _build_dependency_graph(self, source_files: Dict[str, str]) -> Dict[str, List[str]]:
        """Build a simple dependency graph between files."""
        dependencies = {}
        
        for filename, content in source_files.items():
            deps = []
            
            # Find imports that reference other files in the repo
            import_lines = re.findall(r'(?:import|from)\s+([\w.]+)', content)
            for imp in import_lines:
                # Check if this import matches another file in the repo
                for other_file in source_files:
                    other_module = other_file.replace('/', '.').replace('.py', '').replace('.js', '').replace('.ts', '')
                    if imp in other_module or other_module in imp:
                        deps.append(other_file)
            
            dependencies[filename] = list(set(deps))
        
        return dependencies
    
    def _map_tests_to_source(
        self, 
        source_files: Dict[str, str], 
        test_files: Dict[str, str]
    ) -> Dict[str, List[str]]:
        """Map test files to the source files they likely test."""
        mapping = {}
        
        for source_file in source_files:
            related = []
            source_name = source_file.split('/')[-1].replace('.py', '').replace('.js', '').replace('.ts', '')
            
            for test_file in test_files:
                test_name = test_file.split('/')[-1].replace('.py', '').replace('.js', '').replace('.ts', '')
                
                # Check common naming patterns
                if (f"test_{source_name}" in test_name or 
                    f"{source_name}_test" in test_name or
                    f"test{source_name.capitalize()}" in test_name or
                    source_name in test_name):
                    related.append(test_file)
            
            if related:
                mapping[source_file] = related
        
        return mapping


# Singleton instance
code_analysis_agent = CodeAnalysisAgent()