"""Static analysis tools integration: Semgrep, Bandit, Ruff, Pytest."""
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


def _command(tool: str, args: List[str]) -> List[str]:
    """Resolve a CLI tool, falling back to ``python -m <tool>``."""
    executable = shutil.which(tool)
    if executable:
        return [executable, *args]
    return [sys.executable, "-m", tool, *args]


@dataclass
class StaticAnalysisResult:
    """Result from a static analysis tool."""
    tool: str
    passed: bool
    output: str
    findings: List[Dict[str, Any]]
    error: Optional[str] = None


class StaticAnalysisService:
    """Service for running static analysis tools on code."""
    
    def __init__(self, max_file_size: int = 100 * 1024):
        self.max_file_size = max_file_size
        self.temp_dir = Path(tempfile.gettempdir()) / "codereview_analysis"
        self.temp_dir.mkdir(exist_ok=True)
    
    def _write_temp_files(self, files: Dict[str, str]) -> Path:
        """Write files to temporary directory for analysis."""
        import uuid
        run_dir = self.temp_dir / str(uuid.uuid4())
        run_dir.mkdir(parents=True, exist_ok=True)
        
        for file_path, content in files.items():
            # Skip files that are too large
            if len(content.encode('utf-8')) > self.max_file_size:
                logger.warning(f"Skipping large file: {file_path} ({len(content)} bytes)")
                continue

            relative = Path(file_path.replace("\\", "/"))
            if relative.is_absolute() or ".." in relative.parts:
                logger.warning(f"Skipping unsafe path: {file_path}")
                continue

            full_path = run_dir / relative
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding='utf-8')
        
        return run_dir
    
    def _cleanup_temp_dir(self, path: Path):
        """Clean up temporary directory."""
        try:
            import shutil
            shutil.rmtree(path, ignore_errors=True)
        except Exception as e:
            logger.warning(f"Failed to cleanup temp dir {path}: {e}")
    
    @staticmethod
    def _semgrep_config(config: Optional[str]) -> str:
        """Resolve the Semgrep ruleset.

        Priority: explicit argument, SEMGREP_CONFIG env var, bundled rules.
        The bundled rulesheet keeps analysis deterministic and offline-safe.
        """
        if config and config != "auto":
            return config
        env_config = os.environ.get("SEMGREP_CONFIG")
        if env_config:
            return env_config
        local_rules = Path(__file__).with_name("semgrep_rules.yml")
        if local_rules.exists():
            return str(local_rules)
        return config or "auto"

    async def run_semgrep(
        self,
        files: Dict[str, str],
        config: Optional[str] = None,
        timeout: int = 60
    ) -> StaticAnalysisResult:
        """Run Semgrep static analysis."""
        run_dir = self._write_temp_files(files)
        ruleset = self._semgrep_config(config)

        try:
            # Build semgrep command
            cmd = _command("semgrep", [
                "--config", ruleset,
                "--json",
                "--quiet",
                "--metrics", "off",
                "--timeout", "30",
                str(run_dir)
            ])
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    data = json.loads(result.stdout)
                    findings = data.get("results", [])
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool="semgrep",
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings,
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="semgrep",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="semgrep",
                passed=False,
                output="",
                findings=[],
                error="Semgrep not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="semgrep",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    async def run_bandit(
        self,
        files: Dict[str, str],
        timeout: int = 60
    ) -> StaticAnalysisResult:
        """Run Bandit Python security analysis."""
        # Filter to Python files only
        python_files = {k: v for k, v in files.items() if k.endswith('.py')}
        if not python_files:
            return StaticAnalysisResult(
                tool="bandit",
                passed=True,
                output="No Python files to analyze",
                findings=[]
            )
        
        run_dir = self._write_temp_files(python_files)
        
        try:
            cmd = _command("bandit", [
                "-r",
                "-f", "json",
                "-q",
                str(run_dir)
            ])
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    data = json.loads(result.stdout)
                    findings = data.get("results", [])
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool="bandit",
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings,
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="bandit",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="bandit",
                passed=False,
                output="",
                findings=[],
                error="Bandit not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="bandit",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    async def run_ruff(
        self,
        files: Dict[str, str],
        timeout: int = 60
    ) -> StaticAnalysisResult:
        """Run Ruff Python linting."""
        python_files = {k: v for k, v in files.items() if k.endswith('.py')}
        if not python_files:
            return StaticAnalysisResult(
                tool="ruff",
                passed=True,
                output="No Python files to analyze",
                findings=[]
            )
        
        run_dir = self._write_temp_files(python_files)
        
        try:
            cmd = _command("ruff", [
                "check",
                "--output-format", "json",
                str(run_dir)
            ])
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    findings = json.loads(result.stdout)
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool="ruff",
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings,
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="ruff",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="ruff",
                passed=False,
                output="",
                findings=[],
                error="Ruff not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="ruff",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    async def run_pytest(
        self,
        files: Dict[str, str],
        test_files: Dict[str, str],
        timeout: int = 120
    ) -> StaticAnalysisResult:
        """Run Pytest on test files."""
        # Combine source and test files
        all_files = {**files, **test_files}
        python_files = {k: v for k, v in all_files.items() if k.endswith('.py')}
        
        if not python_files:
            return StaticAnalysisResult(
                tool="pytest",
                passed=True,
                output="No Python files to test",
                findings=[]
            )
        
        # Check if there are any test files
        test_file_paths = [k for k in test_files.keys() if k.endswith('.py')]
        if not test_file_paths:
            return StaticAnalysisResult(
                tool="pytest",
                passed=True,
                output="No test files found",
                findings=[]
            )
        
        run_dir = self._write_temp_files(all_files)

        try:
            # pytest-json-report is a third-party plugin. JUnit XML is built in,
            # so the runner works in a bare environment.
            pytest_ini = run_dir / "pytest.ini"
            pytest_ini.write_text(
                "[pytest]\n"
                "pythonpath = .\n"
                "testpaths = .\n"
                "addopts = -q --tb=short --disable-warnings -p no:cacheprovider\n"
            )

            report_file = run_dir / "report.xml"
            runnable_test_files = [
                str(Path(path))
                for path in test_file_paths
                if (run_dir / Path(path.replace("\\", "/"))).exists()
            ][:50]
            if not runnable_test_files:
                return StaticAnalysisResult(
                    tool="pytest",
                    passed=True,
                    output="No runnable test files were written to the sandbox",
                    findings=[],
                )
            cmd = _command("pytest", [
                "-q",
                "--tb=short",
                "--disable-warnings",
                "-p", "no:cacheprovider",
                f"--junitxml={report_file}",
                *runnable_test_files,
            ])

            env = os.environ.copy()
            existing_pythonpath = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = (
                str(run_dir)
                + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
            )

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir,
                env=env,
            )

            findings = self._parse_junit_report(report_file)
            output = (result.stdout or "")[-8000:]
            if result.stderr:
                output += "\nSTDERR:\n" + result.stderr[-2000:]

            return StaticAnalysisResult(
                tool="pytest",
                passed=result.returncode == 0,
                output=output,
                findings=findings,
                error=result.stderr[-2000:] if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="pytest",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="pytest",
                passed=False,
                output="",
                findings=[],
                error="Pytest not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="pytest",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    @staticmethod
    def _parse_junit_report(report_file: Path) -> List[Dict[str, Any]]:
        """Convert a JUnit XML report into a list of failed/errored tests."""
        if not report_file.exists():
            return []

        try:
            root = ET.parse(report_file).getroot()
        except ET.ParseError as exc:
            logger.warning("Failed to parse pytest JUnit report: %s", exc)
            return []

        test_cases = (
            root.findall(".//testcase")
            if root.tag == "testsuites"
            else root.findall(".//testcase")
        )
        findings: List[Dict[str, Any]] = []
        for case in test_cases:
            failure = case.find("failure")
            error = case.find("error")
            problem = failure if failure is not None else error
            if problem is None:
                continue
            findings.append({
                "test": case.get("name", "unknown"),
                "classname": case.get("classname", ""),
                "file": case.get("file", ""),
                "line": case.get("line"),
                "status": "failed" if failure is not None else "error",
                "message": (problem.get("message") or problem.text or "")[:2000],
            })
        return findings

    async def run_all(
        self,
        files: Dict[str, str],
        test_files: Dict[str, str]
    ) -> Dict[str, StaticAnalysisResult]:
        """Run all static analysis tools in parallel."""
        import asyncio
        
        results = await asyncio.gather(
            self.run_semgrep(files),
            self.run_bandit(files),
            self.run_ruff(files),
            self.run_pytest(files, test_files),
            return_exceptions=True
        )
        
        tools = ["semgrep", "bandit", "ruff", "pytest"]
        return {
            tool: result if isinstance(result, StaticAnalysisResult) 
            else StaticAnalysisResult(tool=tool, passed=False, output="", findings=[], error=str(result))
            for tool, result in zip(tools, results)
        }
    
    def check_specific_pattern(
        self,
        files: Dict[str, str],
        pattern: str,
        tool: str = "semgrep"
    ) -> StaticAnalysisResult:
        """Run a specific pattern check (for conflict resolution)."""
        run_dir = self._write_temp_files(files)
        
        try:
            if tool == "semgrep":
                # Create a temporary rule file
                import yaml
                rule = {
                    "rules": [{
                        "id": "custom-check",
                        "pattern": pattern,
                        "message": "Custom pattern match",
                        "languages": ["python", "javascript", "typescript", "go", "java"],
                        "severity": "ERROR"
                    }]
                }
                rule_file = run_dir / "custom_rule.yml"
                rule_file.write_text(yaml.dump(rule))
                
                cmd = _command("semgrep", [
                    "--config", str(rule_file),
                    "--json",
                    "--quiet",
                    "--metrics", "off",
                    str(run_dir)
                ])
            else:
                raise ValueError(f"Custom pattern check not supported for {tool}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    data = json.loads(result.stdout)
                    findings = data.get("results", [])
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool=tool,
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool=tool,
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)


# Singleton instance
static_analysis = StaticAnalysisService()